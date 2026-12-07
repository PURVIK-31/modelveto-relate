import type {
  AuditResult,
  ErrorBody,
  ErrorEnvelope,
  EvidenceRecord,
  ExportCertificateResponse,
  HealthResponse,
  ImpactEntry,
  LineageGraph,
  ModelDetailResponse,
  PolicySummary,
  ProjectAuditResult,
  ReplacementCandidate,
  SimulationResult,
  VerificationResult,
} from "../contracts/models";

export class ModelVetoApiError extends Error {
  readonly code: ErrorBody["code"] | "network_error";
  readonly retryable: boolean;
  readonly details?: Record<string, string> | null;
  readonly status?: number;
  /** Seconds from the Retry-After header (429/503), when the server sent one. */
  readonly retryAfterSeconds?: number;

  constructor(
    message: string,
    code: ErrorBody["code"] | "network_error",
    retryable = false,
    details?: Record<string, string> | null,
    status?: number,
    retryAfterSeconds?: number,
  ) {
    super(message);
    this.name = "ModelVetoApiError";
    this.code = code;
    this.retryable = retryable;
    this.details = details;
    this.status = status;
    this.retryAfterSeconds = retryAfterSeconds;
  }
}

/** Parse Retry-After as delta-seconds or an HTTP date; undefined when absent or invalid. */
export function parseRetryAfter(value: string | null | undefined, now = Date.now()): number | undefined {
  if (!value) return undefined;
  const trimmed = value.trim();
  if (/^\d+$/.test(trimmed)) return Math.min(Number(trimmed), 3600);
  const date = Date.parse(trimmed);
  if (Number.isNaN(date)) return undefined;
  return Math.min(Math.max(0, Math.ceil((date - now) / 1000)), 3600);
}

export interface ApiClientOptions {
  baseUrl?: string;
  fetchImpl?: typeof fetch;
}

export class ModelVetoApiClient {
  private readonly baseUrl: string;
  private readonly fetchImpl: typeof fetch;

  constructor(options: ApiClientOptions = {}) {
    this.baseUrl = (options.baseUrl ?? "/api").replace(/\/+$/, "");
    this.fetchImpl = options.fetchImpl ?? fetch.bind(globalThis);
  }

  private async request<T>(path: string, init?: RequestInit): Promise<T> {
    let response: Response;
    try {
      response = await this.fetchImpl(`${this.baseUrl}${path}`, {
        ...init,
        headers: {
          "Content-Type": "application/json",
          ...(init?.headers ?? {}),
        },
      });
    } catch (err) {
      throw new ModelVetoApiError(
        err instanceof Error ? err.message : "Backend API unreachable",
        "network_error",
        true,
      );
    }

    if (!response.ok) {
      const retryAfter = parseRetryAfter(response.headers?.get?.("Retry-After"));
      let body: ErrorEnvelope | null;
      try {
        body = (await response.json()) as ErrorEnvelope;
      } catch {
        body = null;
      }

      if (body?.error) {
        throw new ModelVetoApiError(
          body.error.message,
          body.error.code,
          body.error.retryable,
          body.error.details,
          response.status,
          retryAfter,
        );
      }

      throw new ModelVetoApiError(
        `API request failed with HTTP ${response.status}`,
        "internal",
        response.status >= 500 || response.status === 429,
        null,
        response.status,
        retryAfter,
      );
    }

    return (await response.json()) as T;
  }

  getHealth(): Promise<HealthResponse> {
    return this.request<HealthResponse>("/health");
  }

  getPolicies(): Promise<PolicySummary[]> {
    return this.request<PolicySummary[]>("/policies");
  }

  getModel(revisionId: string): Promise<ModelDetailResponse> {
    return this.request<ModelDetailResponse>(
      `/models/${encodeURIComponent(revisionId)}`,
    );
  }

  getLineage(
    revisionId: string,
    depth = 12,
    policyId = "policy:strict-permissive@1",
  ): Promise<LineageGraph> {
    return this.request<LineageGraph>(
      `/lineage/${encodeURIComponent(revisionId)}?depth=${depth}&policy_id=${encodeURIComponent(policyId)}`,
    );
  }

  getEvidence(evidenceId: string): Promise<EvidenceRecord> {
    return this.request<EvidenceRecord>(
      `/evidence/${encodeURIComponent(evidenceId)}`,
    );
  }

  getImpact(revisionId: string, depth = 12): Promise<ImpactEntry[]> {
    return this.request<ImpactEntry[]>(
      `/impact/${encodeURIComponent(revisionId)}?depth=${depth}`,
    );
  }

  auditModel(payload: {
    repo_id: string;
    revision?: string;
    policy_id: string;
    slot_requirements?: Record<string, unknown>;
  }): Promise<AuditResult> {
    return this.request<AuditResult>("/audit/model", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  auditProject(payload: {
    application_id?: string;
    manifest?: Record<string, unknown>;
    policy_id: string;
  }): Promise<ProjectAuditResult> {
    return this.request<ProjectAuditResult>("/audit/project", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  findReplacements(payload: {
    application_id: string;
    slot: string;
    policy_id: string;
    limit?: number;
  }): Promise<ReplacementCandidate[]> {
    return this.request<ReplacementCandidate[]>("/replacements/find", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  simulateReplacement(payload: {
    application_id: string;
    slot: string;
    candidate_revision_id: string;
    policy_id: string;
  }): Promise<SimulationResult> {
    return this.request<SimulationResult>("/replacements/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  exportCertificate(payload: {
    decision_id: string;
  }): Promise<ExportCertificateResponse> {
    return this.request<ExportCertificateResponse>("/certificates/export", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }

  verifyCertificate(payload: {
    bundle_path: string;
  }): Promise<VerificationResult> {
    return this.request<VerificationResult>("/certificates/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  }
}
