/**
 * Shared ModelVeto interface types (contract version mv-api/0.3).
 * Mirrors backend/app/contracts/models.py and docs/API_CONTRACT.md.
 * Do not add undocumented fields without a coordinated contract update.
 */

export type Verdict = "PASS" | "BLOCK" | "UNKNOWN";

export type Severity = "BLOCK" | "UNKNOWN" | "INFO";

export type ReasonCode =
  | "DENIED_LICENSE"
  | "LICENSE_NOT_ALLOWED"
  | "SLOT_REQUIREMENT_VIOLATED"
  | "MISSING_LICENSE_EVIDENCE"
  | "UNSUPPORTED_LICENSE_EXPRESSION"
  | "CONTRADICTORY_LICENSE_EVIDENCE"
  | "CONTRADICTORY_ANCESTRY_EVIDENCE"
  | "UNRESOLVED_PARENT"
  | "INACCESSIBLE_PARENT"
  | "UNDECLARED_ROOT"
  | "TRAVERSAL_LIMIT"
  | "CYCLE_DETECTED"
  | "MISSING_SLOT_METADATA"
  | "SOURCE_UNAVAILABLE"
  | "FOUNDATION_ROOT_EVIDENCED"
  | "PARENT_REVISION_NOT_PINNED_BY_SOURCE"
  | "ARTIFACT_HEADER_NOT_INSPECTED";

export type SourceKind =
  | "hub_api"
  | "model_card"
  | "license_file"
  | "config_json"
  | "adapter_config"
  | "gguf_header"
  | "org_attestation"
  | "publisher_documentation";

export type EvidenceStatus =
  | "ok"
  | "missing"
  | "unparseable"
  | "unavailable"
  | "truncated";

export type ClaimSource =
  | "hub_tag"
  | "hub_api"
  | "model_card"
  | "license_file"
  | "adapter_config"
  | "gguf_header"
  | "org_attestation"
  | "publisher_documentation";

export type AncestryRelation =
  | "finetune"
  | "adapter"
  | "merge"
  | "quantized"
  | "unknown";

export type ParentBasis = "pinned_by_source" | "declared_repo_only";

export type GapKind =
  | "missing_license"
  | "missing_parent_declaration"
  | "unresolved_parent"
  | "unavailable_source"
  | "unsupported_license_expression"
  | "unparseable_source"
  | "traversal_limit"
  | "cycle_detected"
  | "missing_slot_metadata";

export type VerificationStatus =
  | "VERIFIED"
  | "TAMPERED"
  | "MISSING_EVIDENCE"
  | "INCOMPLETE_CLOSURE"
  | "VERDICT_MISMATCH"
  | "INVALID_VERSION"
  | "MALFORMED";

export type WorkflowStage = "AUDIT" | "EXPLAIN" | "REPLACE" | "VERIFY";

export type DataProvenance =
  | "live_backend"
  | "wasm_real_evidence"
  | "certificate_bundle"
  | "synthetic_fixture";

export type PropValue = string | number | boolean | null | string[];

export interface EvidenceRecord {
  id: string;
  source_kind: SourceKind;
  url: string;
  revision_sha: string | null;
  subject_id: string;
  field: string;
  raw_value: string | null;
  raw_truncated: boolean;
  normalized_value: string | null;
  content_sha256: string | null;
  retrieved_at: string;
  parser: string;
  parser_version: string;
  status: EvidenceStatus;
  bytes_read: number | null;
  synthetic: boolean;
}

export interface LicenseClaim {
  id: string;
  subject_id: string;
  asserted_by: ClaimSource;
  value_raw: string;
  value_normalized: string | null;
  recognized: boolean;
  status: "ok" | "unsupported_expression" | "unparseable";
  evidence_ids: string[];
}

export interface AncestryClaim {
  id: string;
  child_id: string;
  parent_repo_id: string;
  relation: AncestryRelation;
  asserted_by: ClaimSource;
  parent_basis: ParentBasis;
  ordinal: number | null;
  evidence_ids: string[];
}

export interface FoundationClaim {
  id: string;
  subject_id: string;
  asserted_by: ClaimSource;
  assertion: string;
  binding: string;
  basis: string;
  evidence_ids: string[];
}

export interface EvidenceGap {
  id: string;
  subject_id: string;
  kind: GapKind;
  detail: string;
}

export interface Reason {
  code: ReasonCode;
  severity: Severity;
  rule_id: string;
  subject_id: string;
  evidence_ids: string[];
  gap_ids: string[];
  path: string[];
  message: string;
}

export interface LineageNode {
  id: string;
  label: string;
  props: Record<string, PropValue>;
}

export interface LineageEdge {
  source: string;
  target: string;
  type: string;
  props: Record<string, PropValue>;
}

export interface LineageGraph {
  nodes: LineageNode[];
  edges: LineageEdge[];
  truncated: boolean;
}

export interface AuditSubject {
  revision_id: string;
  application_id: string | null;
  slot_id: string | null;
  artifact_ids: string[];
}

export interface AuditResult {
  decision_id: string | null;
  verdict: Verdict;
  approved: boolean;
  subject: AuditSubject;
  policy_id: string;
  reasons: Reason[];
  gaps: EvidenceGap[];
  lineage: LineageGraph;
  evidence_ids: string[];
  engine_version: string;
  evidence_set_sha256: string | null;
  synthetic: boolean;
}

export interface SlotAuditResult {
  slot_id: string;
  result: AuditResult;
}

export interface ProjectAuditResult {
  application_id: string;
  synthetic: boolean;
  verdict: Verdict;
  approved: boolean;
  slots: SlotAuditResult[];
  policy_id: string;
  engine_version: string;
}

export type CandidateStatus = "approved" | "requires_review" | "rejected";

export type FailedConstraint =
  | "licensing_policy"
  | "missing_foundation_evidence"
  | "incomplete_ancestry"
  | "unresolved_license_evidence"
  | "missing_requirement_metadata"
  | "incompatible_task"
  | "incompatible_architecture"
  | "parameter_limit"
  | "artifact_format"
  | "slot_requirement"
  | "other";

export interface ReplacementCandidate {
  revision_id: string;
  rank: number;
  verdict: Verdict;
  requirement_checks: Record<string, Verdict>;
  reasons: Reason[];
  compatibility_note: string;
  /** Additive (optional): approved = PASS, requires_review = UNKNOWN, rejected = BLOCK. */
  status?: CandidateStatus;
  failed_constraints?: FailedConstraint[];
  artifact_id?: string | null;
  parameter_count?: number | null;
  architecture?: string | null;
  task?: string | null;
}

export interface RollbackCheck {
  before_sha256: string;
  during_sha256: string;
  after_sha256: string;
  intermediate_differed: boolean;
  restored: boolean;
}

export interface SimulationResult {
  application_id: string;
  slot_id: string;
  original_revision_id: string;
  candidate_revision_id: string;
  candidate_artifact_id: string | null;
  original: ProjectAuditResult;
  candidate: ProjectAuditResult;
  rollback: RollbackCheck;
  persisted_changes: false;
}

export interface VerificationResult {
  status: VerificationStatus;
  claimed_verdict: Verdict | null;
  recomputed_verdict: Verdict | null;
  problems: string[];
  checked: Record<string, number>;
  modes: Record<string, unknown>;
  refetch: Record<string, unknown> | null;
  note: string;
}

export type ErrorCode =
  | "invalid_input"
  | "not_found"
  | "source_unavailable"
  | "policy_invalid"
  | "store_busy"
  | "payload_too_large"
  | "rate_limited"
  | "internal";

export interface ErrorBody {
  code: ErrorCode;
  message: string;
  retryable: boolean;
  details?: Record<string, string> | null;
}

export interface ErrorEnvelope {
  error: ErrorBody;
}

export interface HealthResponse {
  status: string;
  engine_version: string;
  relate_version: string;
  store: string;
  corpus: string | null;
  store_counts: Record<string, number>;
  working_copy: boolean;
  public_mode: boolean;
}

export interface OrganizationRegistrySummary {
  id: string;
  organization: string;
  illustrative: boolean | null;
  notice: string;
  authority: string;
  effective_date: string;
  sha256: string;
}

export interface PolicySummary {
  id: string;
  name: string;
  version: number;
  sha256: string;
  description: string;
  /** Additive (optional): the organization registry this policy trusts. */
  organization_registry?: OrganizationRegistrySummary | null;
  accepted_foundation_sources?: string[] | null;
  accepted_publisher_assertions?: string[] | null;
}

export interface ArtifactSummary {
  id: string;
  path: string;
  format: string;
  header_status: string;
}

export interface ModelDetailResponse {
  revision_id: string;
  repo_id: string;
  revision_sha: string;
  synthetic: boolean;
  pipeline_tag: string | null;
  architecture: string | null;
  param_count: number | null;
  artifacts: ArtifactSummary[];
  claims: LicenseClaim[];
  ancestry_claims: AncestryClaim[];
  foundation_claims: FoundationClaim[];
  gaps: EvidenceGap[];
  evidence: EvidenceRecord[];
}

export interface ImpactEntry {
  application_id: string;
  slot_id: string;
  used_revision_id: string;
}

export interface ExportCertificateResponse {
  bundle_path: string;
  bundle_sha256: string;
  decision_id: string;
  verdict: Verdict;
}
