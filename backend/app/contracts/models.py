"""Shared ModelVeto interface types (contract version mv-api/0.2; policy semantics mv-policy/0.2).

Source of truth for field names used by REST, CLI --json, MCP tools, certificates and the frontend.
Specs: docs/GRAPH_SCHEMA.md, docs/POLICY_SPEC.md, docs/CERTIFICATE_SPEC.md, docs/API_CONTRACT.md.
Changing these types is a shared-contract change: propose via handoff; coordinator applies and records a decision.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

__all__ = [
    "SHA40_PATTERN",
    "SHA256_PATTERN",
    "AncestryClaim",
    "AncestryRelation",
    "ArtifactSummary",
    "AuditResult",
    "AuditSubject",
    "ClaimSource",
    "ErrorBody",
    "ErrorEnvelope",
    "EvidenceGap",
    "EvidenceRecord",
    "EvidenceStatus",
    "ExportCertificateResponse",
    "FoundationClaim",
    "GapKind",
    "GgufBaseModel",
    "GgufHeaderResult",
    "GgufStatus",
    "HealthResponse",
    "ImpactEntry",
    "LicenseClaim",
    "LineageEdge",
    "LineageGraph",
    "LineageNode",
    "ModelDetailResponse",
    "ParentBasis",
    "PolicySummary",
    "ProjectAuditResult",
    "Reason",
    "ReasonCode",
    "ReplacementCandidate",
    "RollbackCheck",
    "Severity",
    "SimulationResult",
    "SlotAuditResult",
    "SourceKind",
    "Verdict",
    "VerificationResult",
    "VerificationStatus",
    "aggregate_verdicts",
]

SHA40_PATTERN = r"^[0-9a-f]{40}$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
MAX_RAW_VALUE_CHARS = 4096


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# ---------------------------------------------------------------- enums (POLICY_SPEC §1, §5; GRAPH_SCHEMA §3)
class Verdict(StrEnum):
    PASS = "PASS"
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"


_VERDICT_RANK = {Verdict.PASS: 0, Verdict.UNKNOWN: 1, Verdict.BLOCK: 2}


def aggregate_verdicts(verdicts: list[Verdict]) -> Verdict:
    """Precedence BLOCK > UNKNOWN > PASS (POLICY_SPEC §1). An empty list is UNKNOWN (fail closed)."""
    if not verdicts:
        return Verdict.UNKNOWN
    return max(verdicts, key=lambda v: _VERDICT_RANK[v])


class Severity(StrEnum):
    BLOCK = "BLOCK"
    UNKNOWN = "UNKNOWN"
    INFO = "INFO"


class ReasonCode(StrEnum):
    # BLOCK
    DENIED_LICENSE = "DENIED_LICENSE"
    LICENSE_NOT_ALLOWED = "LICENSE_NOT_ALLOWED"
    SLOT_REQUIREMENT_VIOLATED = "SLOT_REQUIREMENT_VIOLATED"
    # UNKNOWN
    MISSING_LICENSE_EVIDENCE = "MISSING_LICENSE_EVIDENCE"
    UNSUPPORTED_LICENSE_EXPRESSION = "UNSUPPORTED_LICENSE_EXPRESSION"
    CONTRADICTORY_LICENSE_EVIDENCE = "CONTRADICTORY_LICENSE_EVIDENCE"
    CONTRADICTORY_ANCESTRY_EVIDENCE = "CONTRADICTORY_ANCESTRY_EVIDENCE"
    UNRESOLVED_PARENT = "UNRESOLVED_PARENT"
    INACCESSIBLE_PARENT = "INACCESSIBLE_PARENT"
    UNDECLARED_ROOT = "UNDECLARED_ROOT"
    TRAVERSAL_LIMIT = "TRAVERSAL_LIMIT"
    CYCLE_DETECTED = "CYCLE_DETECTED"
    MISSING_SLOT_METADATA = "MISSING_SLOT_METADATA"
    SOURCE_UNAVAILABLE = "SOURCE_UNAVAILABLE"
    # INFO
    FOUNDATION_ROOT_EVIDENCED = "FOUNDATION_ROOT_EVIDENCED"
    PARENT_REVISION_NOT_PINNED_BY_SOURCE = "PARENT_REVISION_NOT_PINNED_BY_SOURCE"
    ARTIFACT_HEADER_NOT_INSPECTED = "ARTIFACT_HEADER_NOT_INSPECTED"


REASON_SEVERITY: dict[ReasonCode, Severity] = {
    ReasonCode.DENIED_LICENSE: Severity.BLOCK,
    ReasonCode.LICENSE_NOT_ALLOWED: Severity.BLOCK,
    ReasonCode.SLOT_REQUIREMENT_VIOLATED: Severity.BLOCK,
    ReasonCode.MISSING_LICENSE_EVIDENCE: Severity.UNKNOWN,
    ReasonCode.UNSUPPORTED_LICENSE_EXPRESSION: Severity.UNKNOWN,
    ReasonCode.CONTRADICTORY_LICENSE_EVIDENCE: Severity.UNKNOWN,
    ReasonCode.CONTRADICTORY_ANCESTRY_EVIDENCE: Severity.UNKNOWN,
    ReasonCode.UNRESOLVED_PARENT: Severity.UNKNOWN,
    ReasonCode.INACCESSIBLE_PARENT: Severity.UNKNOWN,
    ReasonCode.UNDECLARED_ROOT: Severity.UNKNOWN,
    ReasonCode.TRAVERSAL_LIMIT: Severity.UNKNOWN,
    ReasonCode.CYCLE_DETECTED: Severity.UNKNOWN,
    ReasonCode.MISSING_SLOT_METADATA: Severity.UNKNOWN,
    ReasonCode.SOURCE_UNAVAILABLE: Severity.UNKNOWN,
    ReasonCode.FOUNDATION_ROOT_EVIDENCED: Severity.INFO,
    ReasonCode.PARENT_REVISION_NOT_PINNED_BY_SOURCE: Severity.INFO,
    ReasonCode.ARTIFACT_HEADER_NOT_INSPECTED: Severity.INFO,
}


class SourceKind(StrEnum):
    HUB_API = "hub_api"
    MODEL_CARD = "model_card"
    LICENSE_FILE = "license_file"
    CONFIG_JSON = "config_json"
    ADAPTER_CONFIG = "adapter_config"
    GGUF_HEADER = "gguf_header"
    ORG_ATTESTATION = "org_attestation"  # organization-curated statement (e.g. foundation-model registry entry)
    # Publisher-authored document (model card section, technical report) with a verbatim, hash-pinned excerpt.
    # Publisher-DECLARED evidence: never an independent guarantee of training provenance (POLICY_SPEC §4.3).
    PUBLISHER_DOCUMENTATION = "publisher_documentation"


class EvidenceStatus(StrEnum):
    OK = "ok"
    MISSING = "missing"
    UNPARSEABLE = "unparseable"
    UNAVAILABLE = "unavailable"
    TRUNCATED = "truncated"


class ClaimSource(StrEnum):
    HUB_TAG = "hub_tag"
    HUB_API = "hub_api"
    MODEL_CARD = "model_card"
    LICENSE_FILE = "license_file"
    ADAPTER_CONFIG = "adapter_config"
    GGUF_HEADER = "gguf_header"
    ORG_ATTESTATION = "org_attestation"
    PUBLISHER_DOCUMENTATION = "publisher_documentation"


class FoundationAssertion(StrEnum):
    """What a foundation-origin source asserts about a revision (POLICY_SPEC §4.3). Closed vocabulary."""

    ATTESTED_ROOT = "attested_root"  # organization registry entry: this exact revision is a foundation root
    PRETRAINING_DECLARED = "pretraining_declared"  # publisher states it pretrained this exact model (data/tokens)
    TRAINING_MENTIONED = "training_mentioned"  # weak: training described without a pretraining run for this model
    DERIVATION_DECLARED = "derivation_declared"  # publisher states it derives from another model (contradiction)


class FoundationBinding(StrEnum):
    """How a foundation-origin source is bound to the exact subject revision (POLICY_SPEC §4.3)."""

    ORG_ASSERTED = "org_asserted"  # the organization's own statement about this exact revision id
    EXACT_REVISION = "exact_revision"  # document is a file of the subject repository at the subject commit
    CITED_BY_EXACT_REVISION = "cited_by_exact_revision"  # external versioned document cited by that pinned card
    UNBOUND = "unbound"  # revision mismatch, unpinned document, missing hash, or no citation from the subject


class AncestryRelation(StrEnum):
    FINETUNE = "finetune"
    ADAPTER = "adapter"
    MERGE = "merge"
    QUANTIZED = "quantized"
    UNKNOWN = "unknown"


class ParentBasis(StrEnum):
    PINNED_BY_SOURCE = "pinned_by_source"
    DECLARED_REPO_ONLY = "declared_repo_only"


class GapKind(StrEnum):
    MISSING_LICENSE = "missing_license"
    MISSING_PARENT_DECLARATION = "missing_parent_declaration"
    UNRESOLVED_PARENT = "unresolved_parent"
    UNAVAILABLE_SOURCE = "unavailable_source"
    UNSUPPORTED_LICENSE_EXPRESSION = "unsupported_license_expression"
    UNPARSEABLE_SOURCE = "unparseable_source"
    TRAVERSAL_LIMIT = "traversal_limit"
    CYCLE_DETECTED = "cycle_detected"
    MISSING_SLOT_METADATA = "missing_slot_metadata"


class GgufStatus(StrEnum):
    OK = "ok"
    RANGE_NOT_SUPPORTED = "range_not_supported"
    BYTE_CAP_EXCEEDED = "byte_cap_exceeded"
    TIMEOUT = "timeout"
    PARSE_ERROR = "parse_error"
    HTTP_ERROR = "http_error"
    REDIRECT_REFUSED = "redirect_refused"


class VerificationStatus(StrEnum):
    VERIFIED = "VERIFIED"
    TAMPERED = "TAMPERED"
    MISSING_EVIDENCE = "MISSING_EVIDENCE"
    INCOMPLETE_CLOSURE = "INCOMPLETE_CLOSURE"
    VERDICT_MISMATCH = "VERDICT_MISMATCH"
    INVALID_VERSION = "INVALID_VERSION"
    MALFORMED = "MALFORMED"


# ---------------------------------------------------------------- evidence and claims (GRAPH_SCHEMA §3)
class EvidenceRecord(_Contract):
    """Immutable captured evidence. `id` = 'ev:' + sha256(canonical JSON of the record without `id`)."""

    id: str = Field(pattern=r"^ev:[0-9a-f]{64}$")
    source_kind: SourceKind
    url: str
    revision_sha: str | None = Field(default=None, pattern=SHA40_PATTERN)
    subject_id: str
    field: str
    raw_value: str | None = Field(default=None, max_length=MAX_RAW_VALUE_CHARS)
    raw_truncated: bool = False
    normalized_value: str | None = None
    content_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    retrieved_at: str  # ISO-8601 UTC; excluded from verdict computation
    parser: str
    parser_version: str
    status: EvidenceStatus
    bytes_read: int | None = Field(default=None, ge=0)
    synthetic: bool = False  # True for labeled synthetic fixtures; never mixed into the real corpus unflagged


class LicenseClaim(_Contract):
    id: str
    subject_id: str
    asserted_by: ClaimSource
    value_raw: str
    value_normalized: str | None = None
    recognized: bool
    status: Literal["ok", "unsupported_expression", "unparseable"]
    evidence_ids: list[str] = Field(min_length=1)


class AncestryClaim(_Contract):
    id: str
    child_id: str
    parent_repo_id: str
    relation: AncestryRelation
    asserted_by: ClaimSource
    parent_basis: ParentBasis
    ordinal: int | None = None
    evidence_ids: list[str] = Field(min_length=1)


class FoundationClaim(_Contract):
    """Positive evidence that a revision is a foundation-model root (no parents). POLICY_SPEC §4.2.

    Only sources listed in the policy's `accepted_foundation_sources` establish a root. Never auto-approves.
    """

    id: str
    subject_id: str
    asserted_by: ClaimSource
    assertion: FoundationAssertion
    binding: FoundationBinding
    basis: str = Field(max_length=512)
    evidence_ids: list[str] = Field(min_length=1)


class EvidenceGap(_Contract):
    id: str
    subject_id: str
    kind: GapKind
    detail: str


# ---------------------------------------------------------------- results (POLICY_SPEC §5, API_CONTRACT §1)
class Reason(_Contract):
    code: ReasonCode
    severity: Severity
    rule_id: str
    subject_id: str
    evidence_ids: list[str] = Field(default_factory=list)
    gap_ids: list[str] = Field(default_factory=list)
    path: list[str] = Field(default_factory=list, description="Revision ids from target to subject")
    message: str


class LineageNode(_Contract):
    id: str
    label: str
    props: dict[str, str | int | bool | None | list[str]] = Field(default_factory=dict)


class LineageEdge(_Contract):
    source: str
    target: str
    type: str
    props: dict[str, str | int | bool | None | list[str]] = Field(default_factory=dict)


class LineageGraph(_Contract):
    nodes: list[LineageNode] = Field(default_factory=list)
    edges: list[LineageEdge] = Field(default_factory=list)
    truncated: bool = False


class AuditSubject(_Contract):
    revision_id: str
    application_id: str | None = None
    slot_id: str | None = None
    artifact_ids: list[str] = Field(default_factory=list)


class AuditResult(_Contract):
    decision_id: str | None = None
    verdict: Verdict
    approved: bool
    subject: AuditSubject
    policy_id: str
    reasons: list[Reason]
    gaps: list[EvidenceGap] = Field(default_factory=list)
    lineage: LineageGraph = Field(default_factory=LineageGraph)
    evidence_ids: list[str] = Field(default_factory=list)
    engine_version: str
    evidence_set_sha256: str | None = Field(default=None, pattern=SHA256_PATTERN)
    synthetic: bool = False  # True when any evaluated revision or evidence is a labeled synthetic fixture


class SlotAuditResult(_Contract):
    slot_id: str
    result: AuditResult


class ProjectAuditResult(_Contract):
    application_id: str
    synthetic: bool
    verdict: Verdict
    approved: bool
    slots: list[SlotAuditResult]
    policy_id: str
    engine_version: str


class ReplacementCandidate(_Contract):
    revision_id: str
    rank: int = Field(ge=1)
    verdict: Verdict
    requirement_checks: dict[str, Verdict]
    reasons: list[Reason] = Field(default_factory=list)
    compatibility_note: str = (
        "Policy and declared-requirement fit only; functional equivalence is not tested."
    )
    # Additive (mv-api/0.3 compatible, D-036): derived only from the evaluator's reasons and the revision's metadata.
    status: Literal["approved", "requires_review", "rejected"] | None = None  # PASS / UNKNOWN / BLOCK
    failed_constraints: list[str] = Field(default_factory=list)
    artifact_id: str | None = None
    parameter_count: int | None = None
    architecture: str | None = None
    task: str | None = None


class RollbackCheck(_Contract):
    before_sha256: str = Field(pattern=SHA256_PATTERN, description="Hash of canonical logical snapshot")
    during_sha256: str = Field(pattern=SHA256_PATTERN)
    after_sha256: str = Field(pattern=SHA256_PATTERN)
    intermediate_differed: bool
    restored: bool


class SimulationResult(_Contract):
    application_id: str
    slot_id: str
    original_revision_id: str
    candidate_revision_id: str
    candidate_artifact_id: str | None = None  # artifact the swapped USES edge pinned during simulation
    original: ProjectAuditResult
    candidate: ProjectAuditResult
    rollback: RollbackCheck
    persisted_changes: Literal[False] = False


class VerificationResult(_Contract):
    status: VerificationStatus
    claimed_verdict: Verdict | None = None
    recomputed_verdict: Verdict | None = None
    problems: list[str] = Field(default_factory=list)
    checked: dict[str, int] = Field(default_factory=dict)
    # Verification modes actually performed (CERTIFICATE_SPEC §1.2): "integrity" (hashes, canonical form, structure),
    # "recomputation" (claims re-derived from evidence, decision recomputed by trusted code), "refetch" (pinned
    # sources re-read live and compared). Native Relate replay is a separate command (`replay`).
    modes: list[str] = Field(default_factory=list)
    refetch: dict[str, int] | None = None
    note: str = (
        "Integrity and recomputation only; does not authenticate the bundle creator or upstream claims."
    )


# ---------------------------------------------------------------- repository scanner (MV-024, API_CONTRACT §7)
class ModelReference(_Contract):
    """One model reference found statically in repository code (never executed)."""

    file: str
    line: int = Field(ge=0)
    call: str
    repo_id: str | None = None  # set only when the id resolved statically (literal / module constant)
    revision: str | None = Field(default=None, pattern=SHA40_PATTERN)  # commit only; branches/tags are not pins
    filename: str | None = None
    status: Literal["literal", "constant", "dynamic", "local_path", "invalid", "absent"]
    detail: str = ""


class RepositoryScanResult(_Contract):
    root: str
    files_scanned: int
    files_skipped: int
    references: list[ModelReference] = Field(default_factory=list)
    scanner: str = "python-ast@1"
    note: str = ("Narrow static scan of supported call shapes; code was not executed. Dynamic or unresolved "
                 "references are reported, never dropped, and prevent automatic approval.")


class ReferenceFinding(_Contract):
    """Why a scanned reference prevents automatic approval (always UNKNOWN severity: never auto-approved)."""

    reference: ModelReference
    issue: Literal["dynamic_reference", "local_path", "invalid_reference", "not_ingested", "undeclared_in_manifest",
                   "revision_differs_from_manifest"]
    message: str


class RepositoryAuditResult(_Contract):
    scan: RepositoryScanResult
    manifest_source: Literal["repository_manifest", "generated_from_scan", "none"]
    project: ProjectAuditResult | None = None
    findings: list[ReferenceFinding] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    verdict: Verdict
    approved: bool
    policy_id: str
    engine_version: str


# ---------------------------------------------------------------- GGUF bridge output (API_CONTRACT §5)
class GgufBaseModel(_Contract):
    index: int = Field(ge=0)
    name: str | None = None
    organization: str | None = None
    repo_url: str | None = None


class GgufHeaderResult(_Contract):
    schema_: Literal["mv-gguf-header/1"] = Field(alias="schema", default="mv-gguf-header/1")
    url: str
    status: GgufStatus
    bytes_transferred: int = Field(ge=0)
    requests: int = Field(ge=0)
    elapsed_ms: int = Field(ge=0)
    kv_count: int | None = None
    tensor_count: int | None = None
    parameter_count: int | None = None
    general: dict[str, str | int | bool | None] = Field(default_factory=dict)
    base_models: list[GgufBaseModel] = Field(default_factory=list)
    keys_present: list[str] = Field(default_factory=list)
    parser: Literal["@huggingface/gguf"] = "@huggingface/gguf"
    parser_version: str
    error: str | None = None

    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


# ---------------------------------------------------------------- REST responses (API_CONTRACT §2, mv-api/0.2)
class HealthResponse(_Contract):
    status: str
    engine_version: str
    relate_version: str
    store: str  # source store (file name only in public mode)
    corpus: str | None = None
    store_counts: dict[str, int] = Field(default_factory=dict)
    working_copy: bool = False  # True: this service reads a private copy of the source store (MEMORY M-025)
    public_mode: bool = False


class OrgRegistryInfo(_Contract):
    """Disclosure of the organization registry a policy trusts (D-035). `illustrative` = fictional example data."""

    id: str
    organization: str | None = None
    illustrative: bool | None = None
    notice: str
    authority: str | None = None
    effective_date: str | None = None
    sha256: str | None = None


class PolicySummary(_Contract):
    id: str
    name: str
    version: int
    sha256: str
    description: str
    organization_registry: OrgRegistryInfo | None = None  # additive (D-035); None for registry-free policies
    accepted_foundation_sources: list[str] | None = None  # additive (D-035): from the ancestry_completeness rule
    accepted_publisher_assertions: list[str] | None = None


class ArtifactSummary(_Contract):
    id: str
    path: str
    format: str
    header_status: str


class ModelDetailResponse(_Contract):
    revision_id: str
    repo_id: str
    revision_sha: str
    synthetic: bool = False
    pipeline_tag: str | None = None
    architecture: str | None = None
    param_count: int | None = None
    artifacts: list[ArtifactSummary] = Field(default_factory=list)
    claims: list[LicenseClaim] = Field(default_factory=list)
    ancestry_claims: list[AncestryClaim] = Field(default_factory=list)
    foundation_claims: list[FoundationClaim] = Field(default_factory=list)
    gaps: list[EvidenceGap] = Field(default_factory=list)
    evidence: list[EvidenceRecord] = Field(default_factory=list)


class ImpactEntry(_Contract):
    application_id: str
    slot_id: str
    used_revision_id: str


class ExportCertificateResponse(_Contract):
    bundle_path: str
    bundle_sha256: str
    decision_id: str
    verdict: Verdict


# ---------------------------------------------------------------- errors (API_CONTRACT §1)
class ErrorBody(_Contract):
    code: Literal[
        "invalid_input", "not_found", "source_unavailable", "policy_invalid", "store_busy", "payload_too_large",
        "rate_limited", "internal"
    ]
    message: str
    retryable: bool = False
    details: dict[str, str] | None = None


class ErrorEnvelope(_Contract):
    error: ErrorBody
