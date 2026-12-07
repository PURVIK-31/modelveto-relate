"""Surface-neutral operations shared by REST (MV-019) and MCP (MV-014).

Each function takes a GraphStore and returns shared contract models. No policy reasoning lives here: it composes the
existing deterministic services (policy.service, simulation.replace, certificates.*). Must run on the graph worker
thread (the store is thread-bound).
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path
from typing import Any

from app.certificates.export import export_audit, export_simulation
from app.certificates.verify import verify_bundle
from app.contracts.models import (
    AncestryClaim,
    ArtifactSummary,
    AuditResult,
    EvidenceGap,
    EvidenceRecord,
    ExportCertificateResponse,
    FoundationClaim,
    ImpactEntry,
    LicenseClaim,
    LineageGraph,
    ModelDetailResponse,
    ProjectAuditResult,
    ReplacementCandidate,
    SimulationResult,
    VerificationResult,
)
from app.graph.queries import LoadError, impact, load_evaluation_input, slot_target
from app.graph.records import repository_id, revision_id
from app.graph.store import GraphStore
from app.graph.writer import GraphWriter
from app.policy.engine import evaluate
from app.policy.input import SlotInfo
from app.policy.manifest import Manifest, ManifestError, manifest_records
from app.policy.overlay import organization_overlay, overlay_in_transaction
from app.policy.profile import Policy
from app.policy.service import audit_project, audit_revision
from app.simulation.replace import find_candidates, simulate_replacement

__all__ = ["DecisionRegistry", "OperationError", "audit_model", "audit_project_op", "export_certificate",
           "find_replacements", "impact_of", "lineage", "model_detail", "resolve_revision", "simulate",
           "verify_certificate"]

_SLOT_REQ_KEYS = {"task", "max_params", "allowed_architectures", "allowed_formats", "artifact"}


class OperationError(ValueError):
    """Maps to the API error envelope: `code` is one of the contract error codes."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class DecisionRegistry:
    """Bounded record of decisions computed by this process, so `export {decision_id}` can recompute them."""

    def __init__(self, capacity: int = 512) -> None:
        self._items: OrderedDict[str, dict[str, Any]] = OrderedDict()
        self._cap = capacity
        self._lock = threading.Lock()

    def put(self, decision_id: str, entry: dict[str, Any]) -> None:
        with self._lock:
            self._items[decision_id] = entry
            self._items.move_to_end(decision_id)
            while len(self._items) > self._cap:
                self._items.popitem(last=False)

    def get(self, decision_id: str) -> dict[str, Any] | None:
        with self._lock:
            return self._items.get(decision_id)


def resolve_revision(store: GraphStore, repo_id: str, revision: str | None) -> str:
    if repo_id.startswith("hf:") and "@" in repo_id:
        return repo_id
    try:
        if revision:
            return revision_id(repo_id, revision)
        row = store.single("MATCH (r:ModelRepository {id: $id}) RETURN r.last_seen_sha AS sha",
                           {"id": repository_id(repo_id)})
    except ValueError as exc:
        raise OperationError("invalid_input", str(exc)) from None
    if not row or not row["sha"]:
        raise OperationError("not_found", f"{repo_id} is not ingested (give a pinned revision or ingest it first)")
    return revision_id(repo_id, row["sha"])


def audit_model(store: GraphStore, policy: Policy, registry: DecisionRegistry, *, repo_id: str,
                revision: str | None = None, slot_requirements: dict | None = None) -> AuditResult:
    rid = resolve_revision(store, repo_id, revision)
    if slot_requirements:
        unknown = set(slot_requirements) - _SLOT_REQ_KEYS
        if unknown:
            raise OperationError("invalid_input", f"unknown slot requirement keys: {sorted(unknown)}")
        req = dict(slot_requirements)
        art = req.pop("artifact", None)
        repo, sha = rid.removeprefix("hf:").split("@")
        slot = SlotInfo(id="slot:ad-hoc/audit", application_id="app:ad-hoc", name="audit",
                        artifact_id=f"art:{repo}@{sha}/{art}" if art else None, **req)
        tr = policy.traversal_rule
        with organization_overlay(store, policy):
            inp = load_evaluation_input(store, rid, max_depth=tr.max_depth, max_nodes=tr.max_nodes, slot=slot)
        res = evaluate(inp, policy)
    else:
        res = audit_revision(store, rid, policy)
        registry.put(res.decision_id, {"kind": "audit", "revision_id": rid, "policy": policy})
    return res


def audit_project_op(store: GraphStore, policy: Policy, registry: DecisionRegistry, *,
                     application_id: str | None = None, manifest: Manifest | None = None) -> ProjectAuditResult:
    if (application_id is None) == (manifest is None):
        raise OperationError("invalid_input", "give exactly one of application_id or manifest")
    if manifest is not None:
        try:
            app, slots, _ = manifest_records(store, manifest)
        except ManifestError as exc:
            raise OperationError("invalid_input", str(exc)) from None
        with store.rollback_only_transaction(), overlay_in_transaction(store, policy):  # never persisted
            GraphWriter(store).upsert_application(app, slots)
            return audit_project(store, app.id, policy)
    res = audit_project(store, application_id, policy)
    for s in res.slots:
        registry.put(s.result.decision_id, {"kind": "audit", "slot_id": s.slot_id, "policy": policy})
    return res


def find_replacements(store: GraphStore, policy: Policy, *, application_id: str, slot: str,
                      limit: int = 10) -> list[ReplacementCandidate]:
    return find_candidates(store, _slot_id(application_id, slot), policy, limit=limit)


def simulate(store: GraphStore, policy: Policy, registry: DecisionRegistry, *, application_id: str, slot: str,
             candidate_revision_id: str) -> SimulationResult:
    sim = simulate_replacement(store, application_id, _slot_id(application_id, slot), candidate_revision_id, policy)
    cand = next(s.result for s in sim.candidate.slots if s.slot_id == sim.slot_id)
    registry.put(cand.decision_id, {"kind": "simulation", "simulation": sim, "policy": policy})
    return sim


def export_certificate(store: GraphStore, registry: DecisionRegistry, cert_dir: Path, *, decision_id: str,
                       created_at: str) -> ExportCertificateResponse:
    entry = registry.get(decision_id)
    if entry is None:
        raise OperationError("not_found", "unknown decision_id: run the audit or simulation on this server first")
    out = Path(cert_dir) / (decision_id.removeprefix("dec:")[:24] + "-" + created_at.replace(":", "").replace("-", ""))
    policy = entry["policy"]
    if entry["kind"] == "simulation":
        info = export_simulation(store, policy, out, entry["simulation"], created_at=created_at)
    else:
        info = export_audit(store, policy, out, created_at=created_at, revision_id=entry.get("revision_id"),
                            slot_id=entry.get("slot_id"))
    if info["decision_id"] != decision_id:
        raise OperationError("invalid_input", "the store changed since this decision was computed; re-run it")
    return ExportCertificateResponse(bundle_path=info["bundle_path"], bundle_sha256=info["bundle_sha256"],
                                     decision_id=info["decision_id"], verdict=info["verdict"])


def verify_certificate(cert_dir: Path, bundle_path: str, *, max_bytes: int | None = None) -> VerificationResult:
    root = Path(cert_dir).resolve()
    target = (root / bundle_path).resolve() if not Path(bundle_path).is_absolute() else Path(bundle_path).resolve()
    if root not in target.parents:
        raise OperationError("invalid_input", "bundle_path must name a bundle inside the server's certificate directory")
    if not target.is_dir():  # same answer on every OS (e.g. "C:/Windows" is relative on Linux)
        raise OperationError("invalid_input", "bundle_path does not name a certificate bundle directory")
    return verify_bundle(target) if max_bytes is None else verify_bundle(target, max_bytes=max_bytes)


def model_detail(store: GraphStore, rid: str) -> ModelDetailResponse:
    rev = store.single("MATCH (v:ModelRevision {id: $id}) RETURN properties(v) AS p", {"id": rid})
    if rev is None:
        raise OperationError("not_found", f"revision not found: {rid}")
    v = rev["p"]
    arts = [r["p"] for r in store.run("MATCH (:ModelRevision {id: $id})-[:HAS_ARTIFACT]->(a:Artifact) "
                                      "RETURN properties(a) AS p ORDER BY p.id", {"id": rid})]
    subjects = [rid, *(a["id"] for a in arts)]
    claims = store.run(
        "MATCH (s)-[:HAS_CLAIM]->(c) WHERE s.id IN $ids MATCH (c)-[:SUPPORTED_BY]->(e:SourceEvidence) "
        "RETURN labels(c) AS l, properties(c) AS p, collect(e.id) AS ev ORDER BY p.id", {"ids": subjects})

    def pick(model, p, ev):
        return model.model_validate({k: x for k, x in p.items() if k in model.model_fields} | {"evidence_ids": sorted(ev)})

    return ModelDetailResponse(
        revision_id=rid, repo_id=v["repo_id"], revision_sha=v["revision_sha"], synthetic=bool(v.get("synthetic")),
        pipeline_tag=v.get("pipeline_tag"), architecture=v.get("architecture"), param_count=v.get("param_count"),
        artifacts=[ArtifactSummary(id=a["id"], path=a["path"], format=a["format"], header_status=a["header_status"])
                   for a in arts],
        claims=[pick(LicenseClaim, c["p"], c["ev"]) for c in claims if "LicenseClaim" in c["l"]],
        ancestry_claims=[pick(AncestryClaim, c["p"], c["ev"]) for c in claims if "AncestryClaim" in c["l"]],
        foundation_claims=[pick(FoundationClaim, c["p"], c["ev"]) for c in claims if "FoundationClaim" in c["l"]],
        gaps=[EvidenceGap.model_validate({k: x for k, x in r["p"].items() if k in EvidenceGap.model_fields})
              for r in store.run("MATCH (s)-[:HAS_GAP]->(g:EvidenceGap) WHERE s.id IN $ids "
                                 "RETURN properties(g) AS p ORDER BY p.id", {"ids": subjects})],
        evidence=[EvidenceRecord.model_validate(r["p"])
                  for r in store.run("MATCH (s)-[:HAS_EVIDENCE]->(e:SourceEvidence) WHERE s.id IN $ids "
                                     "RETURN properties(e) AS p ORDER BY p.id", {"ids": subjects})],
    )


def evidence_record(store: GraphStore, evidence_id: str) -> EvidenceRecord:
    row = store.single("MATCH (e:SourceEvidence {id: $id}) RETURN properties(e) AS p", {"id": evidence_id})
    if row is None:
        raise OperationError("not_found", f"evidence not found: {evidence_id}")
    return EvidenceRecord.model_validate(row["p"])


def lineage(store: GraphStore, policy: Policy, rid: str, depth: int) -> LineageGraph:
    if not 1 <= depth <= 64:
        raise OperationError("invalid_input", "depth must be in 1..64")
    with organization_overlay(store, policy):
        inp = load_evaluation_input(store, rid, max_depth=depth, max_nodes=policy.traversal_rule.max_nodes)
    return evaluate(inp, policy).lineage


def impact_of(store: GraphStore, rid: str, depth: int = 12) -> list[ImpactEntry]:
    return [ImpactEntry(**r) for r in impact(store, rid, depth)]


def _slot_id(application_id: str, slot: str) -> str:
    if slot.startswith("slot:"):
        return slot
    return f"slot:{application_id.removeprefix('app:')}/{slot}"


def slot_exists(store: GraphStore, slot_id: str) -> bool:
    try:
        slot_target(store, slot_id)
    except LoadError:
        return False
    return True
