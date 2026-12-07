"""Engine-authored Cypher templates (MV-008) and the bounded evaluation-input loader.

Every template is identified by a stable id; its sha256 is recorded in certificates for audit only (a verifier never
executes query text from a bundle). Parameters are always bound with `$name`. Variable-length bounds cannot be
parameters in Cypher, so `{max_depth}` is substituted only with a validated integer.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from app.contracts.canonical import sha256_hex
from app.contracts.models import EvidenceGap, EvidenceRecord, FoundationClaim, LicenseClaim
from app.graph.store import GraphStore
from app.policy.input import (
    AncestryClaimInput,
    ArtifactInfo,
    EvaluationInput,
    RepositoryInfo,
    RevisionInfo,
    SlotInfo,
)

__all__ = [
    "QUERIES",
    "LoadError",
    "ancestry",
    "find_cycle_members",
    "impact",
    "load_evaluation_input",
    "load_evidence",
    "query_hashes",
    "slot_target",
]

MAX_DEPTH_CAP = 64

QUERIES: dict[str, str] = {
    # Transitive ancestry with minimum hop count (reference listing; GRAPH_SCHEMA §6).
    "Q_ANCESTRY_V1": (
        "MATCH p = (m:ModelRevision {id: $id})-[:DERIVED_FROM*1..{max_depth}]->(anc:ModelRevision) "
        "RETURN anc.id AS id, min(length(p)) AS hops ORDER BY hops, id"
    ),
    # Reverse impact: application slots whose used revision transitively derives from $id.
    "Q_IMPACT_V1": (
        "MATCH (app:Application)-[:HAS_SLOT]->(s:DependencySlot)-[:USES]->(u:ModelRevision)"
        "-[:DERIVED_FROM*0..{max_depth}]->(x:ModelRevision {id: $id}) "
        "RETURN DISTINCT app.id AS application_id, s.id AS slot_id, u.id AS used_revision_id "
        "ORDER BY application_id, slot_id"
    ),
    # Revisions that lie on a DERIVED_FROM cycle.
    "Q_CYCLES_V1": (
        "MATCH (n:ModelRevision) WHERE EXISTS { MATCH (n)-[:DERIVED_FROM*1..{max_depth}]->(n) } "
        "RETURN n.id AS id ORDER BY id"
    ),
    # One breadth-first level of resolved parents (bounded closure loader).
    "Q_PARENTS_V1": (
        "MATCH (c:ModelRevision)-[d:DERIVED_FROM]->(p:ModelRevision) WHERE c.id IN $ids "
        "RETURN c.id AS child, p.id AS parent, d.claim_ids AS claim_ids ORDER BY child, parent"
    ),
    "Q_REVISIONS_V1": "MATCH (v:ModelRevision) WHERE v.id IN $ids RETURN properties(v) AS p ORDER BY v.id",
    # License / ancestry / foundation claims of closure subjects with their supporting evidence ids.
    "Q_CLOSURE_CLAIMS_V1": (
        "MATCH (s)-[:HAS_CLAIM]->(c) WHERE s.id IN $ids "
        "MATCH (c)-[:SUPPORTED_BY]->(e:SourceEvidence) "
        "RETURN labels(c) AS labels, properties(c) AS p, collect(e.id) AS evidence_ids ORDER BY p.id"
    ),
    "Q_DECLARED_PARENT_REPOS_V1": (
        "MATCH (v:ModelRevision)-[:HAS_CLAIM]->(:AncestryClaim)-[:DECLARES_PARENT]->(r:ModelRepository) "
        "WHERE v.id IN $ids RETURN DISTINCT properties(r) AS p ORDER BY p.id"
    ),
    "Q_ARTIFACTS_V1": (
        "MATCH (v:ModelRevision)-[:HAS_ARTIFACT]->(a:Artifact) WHERE v.id IN $ids "
        "RETURN properties(a) AS p ORDER BY p.id"
    ),
    "Q_GAPS_V1": (
        "MATCH (s)-[:HAS_GAP]->(g:EvidenceGap) WHERE s.id IN $ids RETURN properties(g) AS p ORDER BY p.id"
    ),
    "Q_EVIDENCE_V1": "MATCH (e:SourceEvidence) WHERE e.id IN $ids RETURN properties(e) AS p ORDER BY p.id",
    "Q_SLOT_V1": (
        "MATCH (a:Application)-[:HAS_SLOT]->(s:DependencySlot {id: $slot})-[u:USES]->(v:ModelRevision) "
        "RETURN properties(s) AS slot, a.id AS application_id, v.id AS revision_id, u.artifact_id AS artifact_id"
    ),
}


def query_hashes(ids: list[str] | None = None) -> list[dict[str, str]]:
    return [{"id": q, "sha256": sha256_hex(QUERIES[q])} for q in sorted(ids or QUERIES)]


class LoadError(LookupError):
    pass


def _depth(max_depth: int) -> int:
    if not isinstance(max_depth, int) or isinstance(max_depth, bool) or not 1 <= max_depth <= MAX_DEPTH_CAP:
        raise ValueError(f"max_depth must be an int in 1..{MAX_DEPTH_CAP}")
    return max_depth


def _q(name: str, max_depth: int | None = None) -> str:
    text = QUERIES[name]
    return text.replace("{max_depth}", str(_depth(max_depth))) if max_depth is not None else text


# ---------------------------------------------------------------------- reference queries
def ancestry(store: GraphStore, revision_id: str, max_depth: int = 12) -> list[tuple[str, int]]:
    rows = store.run(_q("Q_ANCESTRY_V1", max_depth), {"id": revision_id})
    return [(r["id"], r["hops"]) for r in rows]


def impact(store: GraphStore, revision_id: str, max_depth: int = 12) -> list[dict[str, str]]:
    return store.run(_q("Q_IMPACT_V1", max_depth), {"id": revision_id})


def find_cycle_members(store: GraphStore, max_depth: int = 12) -> list[str]:
    return [r["id"] for r in store.run(_q("Q_CYCLES_V1", max_depth))]


def slot_target(store: GraphStore, slot_id: str) -> tuple[SlotInfo, str]:
    row = store.single(_q("Q_SLOT_V1"), {"slot": slot_id})
    if row is None:
        raise LoadError(f"slot not found or has no USES edge: {slot_id}")
    s = row["slot"]
    slot = SlotInfo(
        id=s["id"], application_id=row["application_id"], name=s["name"], task=s.get("task"),
        max_params=s.get("max_params"), allowed_architectures=s.get("allowed_architectures"),
        allowed_formats=s.get("allowed_formats"), artifact_id=row.get("artifact_id"),
    )
    return slot, row["revision_id"]


def load_evidence(store: GraphStore, ids: list[str]) -> list[EvidenceRecord]:
    rows = store.run(_q("Q_EVIDENCE_V1"), {"ids": sorted(set(ids))})
    return [EvidenceRecord.model_validate(r["p"]) for r in rows]


# ---------------------------------------------------------------------- bounded loader
def _pick(d: dict[str, Any], model: type, extra: dict[str, Any] | None = None) -> Any:
    fields = model.model_fields
    data = {k: v for k, v in d.items() if k in fields}
    data.update(extra or {})
    return model.model_validate(data)


def load_evaluation_input(
    store: GraphStore,
    revision_id: str,
    *,
    max_depth: int,
    max_nodes: int,
    slot: SlotInfo | None = None,
) -> EvaluationInput:
    """Load the bounded closure of `revision_id` plus everything the evaluator needs.

    Breadth-first, parents in sorted order; stops expanding at `max_depth` hops or `max_nodes` revisions and
    reports unexpanded nodes in `frontier_ids`. Each level is one parameterized query (linear in closure size).
    """
    _depth(max_depth)
    if max_nodes < 1:
        raise ValueError("max_nodes must be >= 1")
    if store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.id AS id", {"id": revision_id}) is None:
        raise LoadError(f"revision not found: {revision_id}")

    depth = {revision_id: 0}
    order = [revision_id]
    frontier: set[str] = set()
    claim_parent: dict[str, str] = {}
    level = [revision_id]
    for d in range(max_depth):
        if not level:
            break
        nxt: list[str] = []
        for r in store.run(_q("Q_PARENTS_V1"), {"ids": sorted(level)}):
            for cid in r["claim_ids"] or []:
                claim_parent[cid] = r["parent"]
            if r["parent"] in depth:
                continue
            if len(depth) >= max_nodes:
                frontier.add(r["child"])
                continue
            depth[r["parent"]] = d + 1
            order.append(r["parent"])
            nxt.append(r["parent"])
        level = nxt
    ids = sorted(depth)
    # Resolutions of claims on the last level (not expanded) are still needed to report the frontier.
    last = [i for i in ids if depth[i] == max_depth]
    if last:
        for r in store.run(_q("Q_PARENTS_V1"), {"ids": last}):
            for cid in r["claim_ids"] or []:
                claim_parent[cid] = r["parent"]
            frontier.add(r["child"])

    revisions = [_pick(r["p"], RevisionInfo) for r in store.run(_q("Q_REVISIONS_V1"), {"ids": ids})]
    artifacts = [_pick(r["p"], ArtifactInfo) for r in store.run(_q("Q_ARTIFACTS_V1"), {"ids": [revision_id]})]
    subjects = ids + [a.id for a in artifacts]

    lcs: list[LicenseClaim] = []
    acs: list[AncestryClaimInput] = []
    fcs: list[FoundationClaim] = []
    for r in store.run(_q("Q_CLOSURE_CLAIMS_V1"), {"ids": subjects}):
        labels, p, ev = r["labels"], r["p"], sorted(r["evidence_ids"])
        if "LicenseClaim" in labels:
            lcs.append(_pick(p, LicenseClaim, {"evidence_ids": ev}))
        elif "AncestryClaim" in labels:
            acs.append(_pick(p, AncestryClaimInput,
                             {"evidence_ids": ev, "parent_revision_id": claim_parent.get(p["id"])}))
        elif "FoundationClaim" in labels:
            fcs.append(_pick(p, FoundationClaim, {"evidence_ids": ev}))

    repos = [_pick(r["p"], RepositoryInfo, {"gated": bool(r["p"].get("gated", False))})
             for r in store.run(_q("Q_DECLARED_PARENT_REPOS_V1"), {"ids": ids})]
    gaps = [_pick(r["p"], EvidenceGap) for r in store.run(_q("Q_GAPS_V1"), {"ids": subjects})]

    return EvaluationInput(
        target_revision_id=revision_id, slot=slot, revisions=revisions, artifacts=artifacts,
        repositories=repos, license_claims=lcs, ancestry_claims=acs, foundation_claims=fcs, gaps=gaps,
        frontier_ids=sorted(frontier),
    ).normalized()


def closure_edges(store: GraphStore, ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for r in store.run(_q("Q_PARENTS_V1"), {"ids": sorted(ids)}):
        out[r["child"]].append(r["parent"])
    return dict(out)
