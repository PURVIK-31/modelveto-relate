"""Replacement candidates and transactional replacement simulation (MV-011).

Candidates: every revision that has an artifact in an allowed format (structural fit) is evaluated by the same pure
evaluator under the slot's declared requirements, then ranked deterministically: PASS first, then fewer failed
constraint categories, then the footprint closest to the model being replaced, then fewer open reasons, then id. Each
candidate carries `status` (approved / requires_review / rejected) and `failed_constraints` derived ONLY from the
evaluator's reasons, so near misses explain themselves (licensing policy, missing foundation evidence, parameter limit,
architecture, ...). UNKNOWN is never presented as approved. Simulation: swap the slot's USES edge inside a native
Relate transaction, re-run every slot check of the application, and ALWAYS roll back; logical snapshots before /
during / after prove the swap happened and the original state was restored (D-021). Nothing is persisted.
Policies naming an organization registry (D-035) run each phase with the registry overlay applied in its own
rolled-back transaction; the rollback check then also proves the store without the overlay is unchanged.
"""

from __future__ import annotations

import re
from contextlib import nullcontext

from app.contracts.models import (
    ReplacementCandidate,
    RollbackCheck,
    Severity,
    SimulationResult,
    Verdict,
)
from app.graph.queries import load_evaluation_input, slot_target
from app.graph.snapshot import logical_snapshot
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.engine import evaluate
from app.policy.overlay import _ACTIVE, active_registry, apply_registry, organization_overlay
from app.policy.profile import Policy
from app.policy.service import audit_project

__all__ = ["SimulationError", "constraint_categories", "find_candidates", "simulate_replacement"]

_RANK = {Verdict.PASS: 0, Verdict.UNKNOWN: 1, Verdict.BLOCK: 2}
MAX_CANDIDATES = 20
_STATUS = {Verdict.PASS: "approved", Verdict.UNKNOWN: "requires_review", Verdict.BLOCK: "rejected"}
_SLOT_NAME = re.compile(r"^Slot requirement '([a-z_]+)'")
_SLOT_CATEGORY = {"task": "incompatible_task", "allowed_architectures": "incompatible_architecture",
                  "max_params": "parameter_limit", "allowed_formats": "artifact_format"}
_CODE_CATEGORY = {
    "LICENSE_NOT_ALLOWED": "licensing_policy", "DENIED_LICENSE": "licensing_policy",
    "UNDECLARED_ROOT": "missing_foundation_evidence",
    "UNRESOLVED_PARENT": "incomplete_ancestry", "INACCESSIBLE_PARENT": "incomplete_ancestry",
    "SOURCE_UNAVAILABLE": "incomplete_ancestry", "CONTRADICTORY_ANCESTRY_EVIDENCE": "incomplete_ancestry",
    "TRAVERSAL_LIMIT": "incomplete_ancestry", "CYCLE_DETECTED": "incomplete_ancestry",
    "MISSING_LICENSE_EVIDENCE": "unresolved_license_evidence",
    "UNSUPPORTED_LICENSE_EXPRESSION": "unresolved_license_evidence",
    "CONTRADICTORY_LICENSE_EVIDENCE": "unresolved_license_evidence",
    "MISSING_SLOT_METADATA": "missing_requirement_metadata",
}


class SimulationError(RuntimeError):
    pass


def constraint_categories(reasons) -> list[str]:
    """Failed-constraint categories from evaluator reasons (INFO ignored). Deterministic, sorted."""
    cats = set()
    for r in reasons:
        if r.severity is Severity.INFO:
            continue
        code = r.code.value
        if code == "SLOT_REQUIREMENT_VIOLATED":
            m = _SLOT_NAME.match(r.message)
            cats.add(_SLOT_CATEGORY.get(m.group(1) if m else "", "slot_requirement"))
        else:
            cats.add(_CODE_CATEGORY.get(code, "other"))
    return sorted(cats)


def _pick_artifact(store: GraphStore, revision_id: str, allowed_formats: list[str] | None) -> str | None:
    rows = store.run("MATCH (:ModelRevision {id: $id})-[:HAS_ARTIFACT]->(a:Artifact) "
                     "RETURN a.id AS id, a.format AS format ORDER BY id", {"id": revision_id})
    for r in rows:
        if not allowed_formats or r["format"] in allowed_formats:
            return r["id"]
    return None


def find_candidates(store: GraphStore, slot_id: str, policy: Policy, limit: int = 10) -> list[ReplacementCandidate]:
    if not 1 <= limit <= MAX_CANDIDATES:
        raise ValueError(f"limit must be in 1..{MAX_CANDIDATES}")
    with organization_overlay(store, policy):
        return _find_candidates(store, slot_id, policy, limit)


def _find_candidates(store: GraphStore, slot_id: str, policy: Policy, limit: int) -> list[ReplacementCandidate]:
    slot, current = slot_target(store, slot_id)
    cur = store.single("MATCH (v:ModelRevision {id: $id}) RETURN v.param_count AS p", {"id": current})
    current_params = cur["p"] if cur else None
    # No metadata pre-filter: task / architecture / parameter mismatches are evaluated (and explained) by the engine,
    # so near misses are visible. Only structural format fit is required to be a candidate at all.
    rows = store.run(
        "MATCH (v:ModelRevision) WHERE v.id <> $current "
        "RETURN v.id AS id, v.param_count AS params, v.architecture AS arch, v.pipeline_tag AS task ORDER BY id",
        {"current": current},
    )
    tr = policy.traversal_rule
    scored = []
    for r in rows:
        art = _pick_artifact(store, r["id"], slot.allowed_formats)
        if slot.allowed_formats and art is None:
            continue  # no artifact in an allowed format: structurally unfit
        cand_slot = slot.model_copy(update={"artifact_id": art})
        inp = load_evaluation_input(store, r["id"], max_depth=tr.max_depth, max_nodes=tr.max_nodes, slot=cand_slot)
        res = evaluate(inp, policy)
        checks: dict[str, Verdict] = {}
        for rule in policy.rules:
            rid = policy.rule_id(rule)
            sevs = {x.severity for x in res.reasons if x.rule_id == rid}
            checks[rule.key] = (Verdict.BLOCK if Severity.BLOCK in sevs
                                else Verdict.UNKNOWN if Severity.UNKNOWN in sevs else Verdict.PASS)
        open_reasons = [x for x in res.reasons if x.severity is not Severity.INFO]
        cats = constraint_categories(res.reasons)
        delta = abs(r["params"] - current_params) if r["params"] is not None and current_params is not None \
            else 1 << 62
        scored.append(((_RANK[res.verdict], len(cats), delta, len(open_reasons), r["id"]), r, art, res, checks, cats))
    scored.sort(key=lambda s: s[0])
    return [
        ReplacementCandidate(revision_id=r["id"], rank=i + 1, verdict=res.verdict, requirement_checks=checks,
                             reasons=res.reasons, status=_STATUS[res.verdict], failed_constraints=cats,
                             artifact_id=art, parameter_count=r["params"], architecture=r["arch"], task=r["task"])
        for i, (_, r, art, res, checks, cats) in enumerate(scored[:limit])
    ]


def simulate_replacement(store: GraphStore, application_id: str, slot_id: str, candidate_revision_id: str,
                         policy: Policy, candidate_artifact_id: str | None = None) -> SimulationResult:
    if store.read_only:
        raise SimulationError("simulation needs a writable store (changes are always rolled back)")
    slot, original_rev = slot_target(store, slot_id)
    if slot.application_id != application_id:
        raise SimulationError(f"slot {slot_id} does not belong to {application_id}")
    if candidate_revision_id == original_rev:
        raise SimulationError("candidate is the revision the slot already uses")
    art = candidate_artifact_id or _pick_artifact(store, candidate_revision_id, slot.allowed_formats)

    reg = policy.organization_registry
    if reg is not None and active_registry(store) is not None:
        raise SimulationError("simulation cannot run inside an already-applied organization registry overlay")
    phase = (lambda: organization_overlay(store, policy)) if reg else (lambda: nullcontext(store))
    base_before = logical_snapshot(store) if reg else None
    with phase():
        original = audit_project(store, application_id, policy)
        before = logical_snapshot(store)
    with store.rollback_only_transaction():
        if reg:  # same overlay, then the swap, in ONE rolled-back transaction (Relate has no nested transactions)
            apply_registry(store, reg)
            setattr(store, _ACTIVE, reg)
        try:
            GraphWriter(store).set_slot_model(slot_id, candidate_revision_id, art)
            _, in_tx_rev = slot_target(store, slot_id)
            if in_tx_rev != candidate_revision_id:
                raise SimulationError("swap not visible inside the transaction")
            during = logical_snapshot(store)
            candidate = audit_project(store, application_id, policy, kind="simulation")
        finally:
            setattr(store, _ACTIVE, None)
    with phase():
        after = logical_snapshot(store)
        _, restored_rev = slot_target(store, slot_id)
    base_ok = base_before is None or logical_snapshot(store) == base_before
    check = RollbackCheck(before_sha256=before, during_sha256=during, after_sha256=after,
                          intermediate_differed=during != before,
                          restored=after == before and restored_rev == original_rev and base_ok)
    if not check.restored or not check.intermediate_differed:
        raise SimulationError(f"rollback verification failed: {check.model_dump()}")
    return SimulationResult(application_id=application_id, slot_id=slot_id, original_revision_id=original_rev,
                            candidate_revision_id=candidate_revision_id, candidate_artifact_id=art,
                            original=original, candidate=candidate,
                            rollback=check)
