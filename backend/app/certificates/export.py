"""Verification bundle export (MV-012, CERTIFICATE_SPEC mv-cert/0.1).

Layout: cert.json · graph.json (evaluation inputs + claimed results) · policy.yaml (exact bytes) ·
evidence/<sha256>.json (canonical records) · simulation.json (replacement decisions only).
All JSON files are canonical bytes, written in binary mode (no newline translation, MEMORY M-011).
Same store state + policy + created_at ⇒ byte-identical bundle.
"""

from __future__ import annotations

from pathlib import Path

from app.contracts.canonical import canonical_bytes, sha256_hex
from app.contracts.models import SimulationResult
from app.graph.queries import load_evaluation_input, load_evidence, query_hashes, slot_target
from app.graph.store import GraphStore
from app.policy.engine import evaluate
from app.policy.input import EvaluationInput
from app.policy.overlay import organization_overlay
from app.policy.profile import Policy
from app.version import CERT_FORMAT, ENGINE_NAME, ENGINE_VERSION, POLICY_SPEC_VERSION, SCHEMA_VERSION

__all__ = ["ExportError", "export_audit", "export_simulation"]

GRAPH_FORMAT = "mv-cert-graph/0.1"
USED_QUERIES = ["Q_PARENTS_V1", "Q_REVISIONS_V1", "Q_CLOSURE_CLAIMS_V1", "Q_DECLARED_PARENT_REPOS_V1",
                "Q_ARTIFACTS_V1", "Q_GAPS_V1", "Q_EVIDENCE_V1", "Q_SLOT_V1"]


class ExportError(RuntimeError):
    pass


def _result_summary(res) -> dict:
    return {"decision_id": res.decision_id, "verdict": res.verdict.value, "approved": res.approved,
            "reasons": [r.model_dump(mode="json") for r in res.reasons]}


def _subject_evidence(store: GraphStore, inp: EvaluationInput) -> set[str]:
    ids = {e for c in [*inp.license_claims, *inp.ancestry_claims, *inp.foundation_claims] for e in c.evidence_ids}
    subjects = [r.id for r in inp.revisions] + [a.id for a in inp.artifacts]
    rows = store.run("MATCH (s)-[:HAS_EVIDENCE]->(e:SourceEvidence) WHERE s.id IN $ids RETURN e.id AS id, "
                     "e.source_kind AS kind",
                     {"ids": sorted(subjects)})
    # License-file text is never a claim (no legal parsing) and may not be redistributable: keep it out of bundles
    # (CERTIFICATE_SPEC §7). Its URL + hash remain in the store and can be re-fetched.
    return ids | {r["id"] for r in rows if r["kind"] != "license_file"}


def _write(path: Path, data: bytes) -> str:
    with open(path, "wb") as fh:
        fh.write(data)
    return sha256_hex(data)


def _export(store: GraphStore, policy: Policy, out_dir: Path, evaluations: list[tuple[str, str, EvaluationInput]],
            *, created_at: str, simulation: SimulationResult | None = None) -> dict:
    out_dir = Path(out_dir)
    if out_dir.exists() and any(out_dir.iterdir()):
        raise ExportError(f"output directory is not empty: {out_dir}")
    (out_dir / "evidence").mkdir(parents=True, exist_ok=True)

    graph_evals, evidence_ids, primary = [], set(), None
    for role, kind, inp in evaluations:
        res = evaluate(inp, policy, kind=kind)
        graph_evals.append({"role": role, "kind": kind, "input": inp.model_dump(mode="json"),
                            "result": _result_summary(res)})
        evidence_ids |= _subject_evidence(store, inp)
        if primary is None or role == "candidate":
            primary = (role, kind, inp, res)
    records = load_evidence(store, sorted(evidence_ids))
    if {r.id for r in records} != evidence_ids:
        raise ExportError(f"evidence missing from store: {sorted(evidence_ids - {r.id for r in records})[:5]}")

    sources = []
    for rec in records:
        body = canonical_bytes(rec.model_dump(mode="json", exclude_none=True))
        digest = _write(out_dir / "evidence" / f"{rec.id.removeprefix('ev:')}.json", body)
        sources.append({"evidence_id": rec.id, "url": rec.url, "revision_sha": rec.revision_sha,
                        "source_kind": rec.source_kind.value, "field": rec.field, "sha256": digest,
                        "synthetic": rec.synthetic})
    graph_doc = {"format": GRAPH_FORMAT, "evaluations": graph_evals}
    graph_sha = _write(out_dir / "graph.json", canonical_bytes(graph_doc))
    policy_sha = _write(out_dir / "policy.yaml", policy.source_bytes)
    role, kind, inp, res = primary
    cert = {
        "format": CERT_FORMAT,
        "engine": {"name": ENGINE_NAME, "version": ENGINE_VERSION, "schema_version": SCHEMA_VERSION,
                   "policy_spec": POLICY_SPEC_VERSION},
        "parsers": sorted({f"{r.parser}@{r.parser_version}" for r in records}),
        "decision": {"id": res.decision_id, "kind": kind, "role": role, "verdict": res.verdict.value,
                     "approved": res.approved, "reasons": [r.model_dump(mode="json") for r in res.reasons]},
        "subject": res.subject.model_dump(mode="json"),
        "policy": {"id": policy.id, "file": "policy.yaml", "sha256": policy_sha},
        "sources": sources,
        "gaps": [{"id": g.id, "kind": g.kind.value, "subject_id": g.subject_id} for g in res.gaps],
        "graph": {"file": "graph.json", "sha256": graph_sha, "evaluations": len(graph_evals),
                  "node_count": sum(len(e["input"]["revisions"]) for e in graph_evals)},
        "rules_evaluated": [policy.rule_id(r) for r in policy.rules],
        "queries": query_hashes(USED_QUERIES),
        "evidence_set_sha256": sha256_hex("\n".join(sorted(evidence_ids))),
        "synthetic": any(r["synthetic"] for e in graph_evals for r in e["input"]["revisions"])
        or any(r.synthetic for r in records),
        "created_at": created_at,
    }
    if simulation is not None:
        sim_sha = _write(out_dir / "simulation.json", canonical_bytes(simulation.model_dump(mode="json")))
        cert["simulation"] = {"file": "simulation.json", "sha256": sim_sha}
    cert["bundle_sha256"] = sha256_hex(canonical_bytes(cert))
    _write(out_dir / "cert.json", canonical_bytes(cert))
    return {"bundle_path": str(out_dir), "bundle_sha256": cert["bundle_sha256"], "decision_id": res.decision_id,
            "verdict": res.verdict.value}


def export_audit(store: GraphStore, policy: Policy, out_dir: Path, *, created_at: str,
                 revision_id: str | None = None, slot_id: str | None = None) -> dict:
    tr = policy.traversal_rule
    if (revision_id is None) == (slot_id is None):
        raise ExportError("give exactly one of revision_id or slot_id")
    slot = None
    with organization_overlay(store, policy):  # D-035: registry attestations only for the policy naming them
        if slot_id:
            slot, revision_id = slot_target(store, slot_id)
        inp = load_evaluation_input(store, revision_id, max_depth=tr.max_depth, max_nodes=tr.max_nodes, slot=slot)
        return _export(store, policy, out_dir, [("audit", "audit", inp)], created_at=created_at)


def export_simulation(store: GraphStore, policy: Policy, out_dir: Path, sim: SimulationResult, *,
                      created_at: str) -> dict:
    """Bundle the original and candidate slot evaluations of a completed (rolled-back) simulation."""
    tr = policy.traversal_rule
    with organization_overlay(store, policy):  # D-035
        slot, current = slot_target(store, sim.slot_id)
        if current != sim.original_revision_id:
            raise ExportError("store state no longer matches the simulation's original revision")
        orig = load_evaluation_input(store, current, max_depth=tr.max_depth, max_nodes=tr.max_nodes, slot=slot)
        cand = load_evaluation_input(store, sim.candidate_revision_id, max_depth=tr.max_depth,
                                     max_nodes=tr.max_nodes,
                                     slot=slot.model_copy(update={"artifact_id": sim.candidate_artifact_id}))
        return _export(store, policy, out_dir, [("original", "audit", orig), ("candidate", "simulation", cand)],
                       created_at=created_at, simulation=sim)
