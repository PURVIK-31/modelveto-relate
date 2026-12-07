"""Graph invariant checker (GRAPH_SCHEMA §5, I1–I10). Returns violations; an empty list means the store is valid."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.contracts.canonical import evidence_id
from app.contracts.models import EvidenceRecord
from app.graph.queries import find_cycle_members
from app.graph.schema import NODE_LABELS, constraint_name
from app.graph.store import GraphStore

__all__ = ["Violation", "check_invariants"]

_SHA40 = re.compile(r"^[0-9a-f]{40}$")


@dataclass(frozen=True)
class Violation:
    invariant: str
    subject: str
    detail: str


def check_invariants(store: GraphStore, *, allow_open_simulation: bool = False) -> list[Violation]:
    v: list[Violation] = []
    run = store.run

    # I1: uniqueness constraints exist and ids are unique per label.
    names = {r.get("name") for r in run("SHOW CONSTRAINTS")}
    for label in NODE_LABELS:
        if constraint_name(label) not in names:
            v.append(Violation("I1", label, "missing uniqueness constraint"))
        for r in run(f"MATCH (n:{label}) WITH n.id AS id, count(*) AS c WHERE id IS NULL OR c > 1 "
                     "RETURN id, c"):
            v.append(Violation("I1", f"{label}:{r['id']}", f"id missing or duplicated ({r['c']})"))

    # I2: evidence is content-addressed (stored properties hash to the id).
    for r in run("MATCH (e:SourceEvidence) RETURN properties(e) AS p"):
        p = r["p"]
        try:
            rec = EvidenceRecord.model_validate(p)
            if evidence_id(rec.model_dump(mode="json")) != rec.id:
                v.append(Violation("I2", p.get("id", "?"), "evidence content does not match its id"))
        except ValueError as exc:
            v.append(Violation("I2", p.get("id", "?"), f"invalid evidence record: {exc}"[:200]))

    # I3: DERIVED_FROM backed by matching ancestry claims.
    for r in run(
        "MATCH (c:ModelRevision)-[d:DERIVED_FROM]->(p:ModelRevision) "
        "RETURN c.id AS child, p.id AS parent, p.repo_id AS parent_repo, d.claim_ids AS claim_ids"
    ):
        ids = r["claim_ids"] or []
        if not ids:
            v.append(Violation("I3", f"{r['child']}->{r['parent']}", "DERIVED_FROM without claim_ids"))
            continue
        found = {x["id"]: x for x in run(
            "MATCH (v:ModelRevision)-[:HAS_CLAIM]->(a:AncestryClaim) WHERE a.id IN $ids "
            "RETURN a.id AS id, v.id AS child, a.parent_repo_id AS parent_repo", {"ids": ids})}
        for cid in ids:
            x = found.get(cid)
            if x is None or x["child"] != r["child"] or x["parent_repo"] != r["parent_repo"]:
                v.append(Violation("I3", cid, f"claim does not back {r['child']} -> {r['parent']}"))

    # I4: exactly one USES per slot.
    if not allow_open_simulation:
        for r in run("MATCH (s:DependencySlot) OPTIONAL MATCH (s)-[u:USES]->() "
                     "WITH s, count(u) AS n WHERE n <> 1 RETURN s.id AS id, n"):
            v.append(Violation("I4", r["id"], f"slot has {r['n']} USES edges"))

    # I5: a revision without ancestry claims has accepted-root evidence or an honest gap.
    for r in run(
        "MATCH (v:ModelRevision) WHERE NOT EXISTS { MATCH (v)-[:HAS_CLAIM]->(:AncestryClaim) } "
        "AND NOT EXISTS { MATCH (v)-[:HAS_CLAIM]->(:FoundationClaim) } "
        "AND NOT EXISTS { MATCH (v)-[:HAS_GAP]->(g:EvidenceGap) "
        "WHERE g.kind IN ['missing_parent_declaration', 'unavailable_source', 'unparseable_source'] } "
        "RETURN v.id AS id"
    ):
        v.append(Violation("I5", r["id"], "no ancestry claim, no foundation claim and no gap explaining why"))

    # I6: every claim has supporting evidence.
    for label in ("LicenseClaim", "AncestryClaim", "FoundationClaim"):
        for r in run(f"MATCH (c:{label}) WHERE NOT EXISTS {{ MATCH (c)-[:SUPPORTED_BY]->(:SourceEvidence) }} "
                     "RETURN c.id AS id"):
            v.append(Violation("I6", r["id"], f"{label} without SUPPORTED_BY evidence"))

    # I7: disagreeing ok license claims on the same subject are linked.
    for r in run(
        "MATCH (s)-[:HAS_CLAIM]->(a:LicenseClaim), (s)-[:HAS_CLAIM]->(b:LicenseClaim) "
        "WHERE a.id < b.id AND a.status = 'ok' AND b.status = 'ok' AND a.value_normalized <> b.value_normalized "
        "AND NOT EXISTS { MATCH (a)-[:CONFLICTS_WITH]-(b) } RETURN a.id AS a, b.id AS b"
    ):
        v.append(Violation("I7", f"{r['a']}|{r['b']}", "conflicting license claims not linked"))

    # I8: resolved revisions are pinned to a full commit sha.
    for r in run("MATCH (v:ModelRevision) WHERE v.resolved = true RETURN v.id AS id, v.revision_sha AS sha"):
        if not isinstance(r["sha"], str) or not _SHA40.match(r["sha"]):
            v.append(Violation("I8", r["id"], "resolved revision without 40-hex sha"))

    # I9: cycle members carry a cycle_detected gap (cycles are recorded data errors, never loops).
    for m in find_cycle_members(store):
        if not run("MATCH (v:ModelRevision {id: $id})-[:HAS_GAP]->(g:EvidenceGap {kind: 'cycle_detected'}) "
                   "RETURN g.id AS id", {"id": m}):
            v.append(Violation("I9", m, "cycle member without cycle_detected gap"))

    # I10: synthetic and real data never mixed.
    corpus = store.corpus()
    if corpus is None:
        v.append(Violation("I10", "StoreMeta", "store has no corpus marker"))
    else:
        want = corpus == "synthetic"
        for label in ("ModelRepository", "ModelRevision", "Artifact", "SourceEvidence", "Application"):
            for r in run(f"MATCH (n:{label}) WHERE coalesce(n.synthetic, false) <> $want RETURN n.id AS id",
                         {"want": want}):
                if label == "ModelRepository" and want:
                    continue  # parent-repo stubs created from claims inherit the corpus of their claim
                if label == "Application" and not want:
                    continue  # real-evidence stores may still hold illustrative (synthetic) app wiring
                v.append(Violation("I10", r["id"], f"{label} synthetic flag does not match corpus {corpus}"))
    return v
