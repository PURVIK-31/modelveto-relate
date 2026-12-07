"""Native Relate replay of a certificate bundle (complements the offline verifier).

1. Run the independent offline verifier; refuse to replay a bundle that is not VERIFIED.
2. Re-derive license/ancestry claims and parent resolutions from the bundled evidence with MV-007 reconciliation
   (bundle claims are not trusted), and rebuild a fresh native Relate store through the normal graph writer
   (content-addressed evidence, invariants I1–I10).
3. Reproduce the important graph results natively: Q_ANCESTRY_V1 closure + hop counts vs the bundle's closure, the
   bounded evaluation input, and the decision (verdict, reasons, decision id). For replacement bundles, re-run the
   swap inside a native transaction and check the candidate result and the rollback.

Honest scope: replay proves the bundled evidence reproduces the claimed graph and decision under trusted code.
Like the verifier, it cannot prove the bundle's evidence is complete or authentic with respect to the original sources
(a fully rewritten, self-consistent bundle with recomputed hashes passes both); re-fetching the pinned sources
(`app.evidence.refetch`) is the check for that.
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

from app.certificates.verify import verify_bundle
from app.contracts.models import EvidenceRecord, SimulationResult
from app.evidence.reconcile import ReconcileContext, derive
from app.graph.invariants import check_invariants
from app.graph.queries import ancestry, load_evaluation_input, slot_target
from app.graph.records import (
    ApplicationRecord,
    ArtifactRecord,
    GraphDataset,
    ParentResolution,
    RepositoryRecord,
    RevisionRecord,
    SlotRecord,
)
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.engine import evaluate
from app.policy.input import EvaluationInput
from app.policy.profile import parse_policy
from app.simulation.replace import simulate_replacement

__all__ = ["ReplayError", "replay_bundle"]


class ReplayError(RuntimeError):
    pass


def _bundle_closure(inp: EvaluationInput, max_depth: int) -> dict[str, int]:
    parents: dict[str, set[str]] = {}
    for c in inp.ancestry_claims:
        if c.parent_revision_id:
            parents.setdefault(c.child_id, set()).add(c.parent_revision_id)
    present = {r.id for r in inp.revisions}
    hops, queue = {inp.target_revision_id: 0}, deque([inp.target_revision_id])
    while queue:
        n = queue.popleft()
        if hops[n] >= max_depth:
            continue
        for p in sorted(parents.get(n, ())):
            if p in present and p not in hops:
                hops[p] = hops[n] + 1
                queue.append(p)
    hops.pop(inp.target_revision_id)
    return hops


def replay_bundle(bundle: str | Path, store_path: str | Path) -> dict:
    bundle, store_path = Path(bundle), Path(store_path)
    verification = verify_bundle(bundle)
    if verification.status.value != "VERIFIED":
        raise ReplayError(f"bundle is {verification.status.value}; refusing to replay: {verification.problems[:3]}")
    if store_path.exists():
        raise ReplayError(f"{store_path} exists; replay needs a new scratch store")
    cert = json.loads((bundle / "cert.json").read_bytes())
    graph = json.loads((bundle / "graph.json").read_bytes())
    policy = parse_policy((bundle / "policy.yaml").read_bytes())
    records = [EvidenceRecord.model_validate(json.loads(f.read_bytes()))
               for f in sorted((bundle / "evidence").iterdir())]
    evals = [(e["role"], e["kind"], EvaluationInput.model_validate(e["input"]), e["result"])
             for e in graph["evaluations"]]
    synthetic = bool(cert.get("synthetic"))
    retrieved = {r.subject_id: r.retrieved_at for r in sorted(records, key=lambda r: r.id)}

    repos: dict[str, RepositoryRecord] = {}
    revs: dict[str, RevisionRecord] = {}
    arts: dict[str, ArtifactRecord] = {}
    gaps: dict[str, object] = {}
    resolved: dict[str, str] = {}
    for _, _, inp, _ in evals:
        for r in inp.repositories:
            repos[r.repo_id.casefold()] = RepositoryRecord(id=r.id, repo_id=r.repo_id, fetch_status=r.fetch_status,
                                                           gated=r.gated, synthetic=synthetic)
        for r in inp.revisions:
            repos.setdefault(r.repo_id.casefold(), RepositoryRecord(
                id=f"hf:{r.repo_id}", repo_id=r.repo_id, fetch_status="ok", synthetic=synthetic))
            revs[r.id] = RevisionRecord(
                id=r.id, repo_id=r.repo_id, revision_sha=r.revision_sha, resolved=r.resolved,
                retrieved_at=retrieved.get(r.id, cert["created_at"]), pipeline_tag=r.pipeline_tag,
                architecture=r.architecture, param_count=r.param_count, param_count_source=r.param_count_source,
                synthetic=r.synthetic)
        for a in inp.artifacts:
            arts[a.id] = ArtifactRecord(id=a.id, revision_id=a.revision_id, path=a.path, format=a.format,
                                        header_status=a.header_status, synthetic=a.synthetic)
        gaps.update({g.id: g for g in inp.gaps})
        resolved.update({c.parent_repo_id.casefold(): c.parent_revision_id for c in inp.ancestry_claims
                         if c.parent_revision_id})
    ctx = ReconcileContext(revisions={k: v.repo_id for k, v in revs.items()},
                           artifacts={k: v.revision_id for k, v in arts.items()}, resolved=resolved,
                           canonical_repo={k: v.repo_id for k, v in repos.items()},
                           repo_status={k: v.fetch_status for k, v in repos.items() if v.fetch_status != "ok"})
    derived = derive(records, ctx)
    checks: list[dict] = []

    def check(name: str, ok: bool, detail: object = None) -> None:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    bundle_claims = {c.id for _, _, inp, _ in evals
                     for c in [*inp.license_claims, *inp.ancestry_claims, *inp.foundation_claims]}
    derived_claims = {c.id for c in [*derived.license_claims, *derived.ancestry_claims, *derived.foundation_claims]}
    check("claims re-derived from evidence == bundle claims", bundle_claims == derived_claims,
          {"bundle": len(bundle_claims), "derived": len(derived_claims)})

    _role0, _, inp0, _ = evals[0]
    apps, slots = [], []
    if inp0.slot is not None:
        apps.append(ApplicationRecord(id=inp0.slot.application_id, name=f"replayed {inp0.slot.application_id}",
                                      description="wiring replayed from a certificate bundle", synthetic=True))
        s = inp0.slot
        slots.append(SlotRecord(id=s.id, application_id=s.application_id, name=s.name, task=s.task,
                                max_params=s.max_params, allowed_architectures=s.allowed_architectures,
                                allowed_formats=s.allowed_formats, uses_revision_id=inp0.target_revision_id,
                                uses_artifact_id=s.artifact_id))
    ds = GraphDataset(
        corpus="synthetic" if synthetic else "real", repositories=sorted(repos.values(), key=lambda r: r.id),
        revisions=sorted(revs.values(), key=lambda r: r.id), artifacts=sorted(arts.values(), key=lambda a: a.id),
        evidence=records, license_claims=derived.license_claims, ancestry_claims=derived.ancestry_claims,
        foundation_claims=derived.foundation_claims,
        parent_resolutions=[ParentResolution(claim_id=r.claim_id, parent_revision_id=r.parent_revision_id)
                            for r in derived.resolutions],
        gaps=sorted(gaps.values(), key=lambda g: g.id), applications=apps, slots=slots,
    )
    tr = policy.traversal_rule
    with GraphStore(store_path) as store:
        GraphWriter(store).load_dataset(ds)
        GraphWriter(store).record_cycle_gaps()
        violations = check_invariants(store)
        check("replayed store satisfies invariants I1-I10", not violations, [v.__dict__ for v in violations][:3])
        for role, kind, inp, claimed in evals:
            native = dict(ancestry(store, inp.target_revision_id, tr.max_depth))
            check(f"[{role}] Q_ANCESTRY_V1 closure and hops == bundle closure",
                  native == _bundle_closure(inp, tr.max_depth), {"native": len(native)})
            if role == "candidate":
                continue  # reproduced through the native simulation below
            slot = slot_target(store, inp.slot.id)[0] if inp.slot else None
            loaded = load_evaluation_input(store, inp.target_revision_id, max_depth=tr.max_depth,
                                           max_nodes=tr.max_nodes, slot=slot)
            check(f"[{role}] native evaluation input == bundle input", loaded.sha256() == inp.sha256())
            res = evaluate(loaded, policy, kind=kind)
            check(f"[{role}] verdict, reasons and decision id reproduced",
                  (res.decision_id, res.verdict.value, [r.model_dump(mode="json") for r in res.reasons])
                  == (claimed["decision_id"], claimed["verdict"], claimed["reasons"]), res.verdict.value)
        sim_file = bundle / "simulation.json"
        if sim_file.exists():
            sim = SimulationResult.model_validate(json.loads(sim_file.read_bytes()))
            cand_claimed = next(c for r, _, _, c in evals if r == "candidate")
            native_sim = simulate_replacement(store, sim.application_id, sim.slot_id, sim.candidate_revision_id,
                                              policy, candidate_artifact_id=sim.candidate_artifact_id)
            cres = next(s.result for s in native_sim.candidate.slots if s.slot_id == sim.slot_id)
            check("[candidate] native transactional swap reproduces candidate decision",
                  (cres.decision_id, cres.verdict.value, [r.model_dump(mode="json") for r in cres.reasons])
                  == (cand_claimed["decision_id"], cand_claimed["verdict"], cand_claimed["reasons"]),
                  cres.verdict.value)
            rb = native_sim.rollback
            check("[candidate] native rollback restored the replayed graph",
                  rb.restored and rb.intermediate_differed and rb.before_sha256 == rb.after_sha256,
                  {"before": rb.before_sha256[:12], "during": rb.during_sha256[:12], "after": rb.after_sha256[:12]})
    return {"bundle": str(bundle), "store": str(store_path), "verification": verification.status.value,
            "corpus": ds.corpus, "checks": checks, "ok": all(c["ok"] for c in checks)}
