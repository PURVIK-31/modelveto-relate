"""Audit service layer: Relate reads → evaluation input → pure evaluator. Called by REST, CLI, MCP and simulation."""

from __future__ import annotations

from app.contracts.models import AuditResult, ProjectAuditResult, SlotAuditResult, aggregate_verdicts
from app.graph.queries import LoadError, load_evaluation_input, slot_target
from app.graph.store import GraphStore
from app.policy.engine import evaluate
from app.policy.input import EvaluationInput
from app.policy.overlay import organization_overlay
from app.policy.profile import Policy
from app.version import ENGINE_VERSION

__all__ = ["audit_project", "audit_revision", "audit_slot", "slot_input"]


def audit_revision(store: GraphStore, revision_id: str, policy: Policy) -> AuditResult:
    tr = policy.traversal_rule
    with organization_overlay(store, policy):
        inp = load_evaluation_input(store, revision_id, max_depth=tr.max_depth, max_nodes=tr.max_nodes)
    return evaluate(inp, policy)


def slot_input(store: GraphStore, slot_id: str, policy: Policy) -> EvaluationInput:
    with organization_overlay(store, policy):
        slot, rev = slot_target(store, slot_id)
        tr = policy.traversal_rule
        return load_evaluation_input(store, rev, max_depth=tr.max_depth, max_nodes=tr.max_nodes, slot=slot)


def audit_slot(store: GraphStore, slot_id: str, policy: Policy, *, kind: str = "audit") -> AuditResult:
    return evaluate(slot_input(store, slot_id, policy), policy, kind=kind)


def audit_project(store: GraphStore, application_id: str, policy: Policy, *, kind: str = "audit") -> ProjectAuditResult:
    with organization_overlay(store, policy):
        return _audit_project(store, application_id, policy, kind=kind)


def _audit_project(store: GraphStore, application_id: str, policy: Policy, *, kind: str) -> ProjectAuditResult:
    app = store.single("MATCH (a:Application {id: $id}) RETURN a.synthetic AS synthetic", {"id": application_id})
    if app is None:
        raise LoadError(f"application not found: {application_id}")
    slot_ids = [r["id"] for r in store.run(
        "MATCH (:Application {id: $id})-[:HAS_SLOT]->(s:DependencySlot) RETURN s.id AS id ORDER BY id",
        {"id": application_id})]
    slots = [SlotAuditResult(slot_id=s, result=audit_slot(store, s, policy, kind=kind)) for s in slot_ids]
    verdict = aggregate_verdicts([s.result.verdict for s in slots])
    return ProjectAuditResult(
        application_id=application_id, synthetic=bool(app["synthetic"]) or any(s.result.synthetic for s in slots),
        verdict=verdict, approved=verdict.value == "PASS", slots=slots, policy_id=policy.id,
        engine_version=ENGINE_VERSION,
    )
