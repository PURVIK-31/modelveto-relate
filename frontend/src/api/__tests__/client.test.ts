import { describe, expect, it, vi } from "vitest";
import { ModelVetoApiClient, ModelVetoApiError, parseRetryAfter } from "../client";

describe("ModelVetoApiClient", () => {
  it("exposes Retry-After seconds on a 429 rate_limited response", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 429,
      headers: new Headers({ "Retry-After": "7" }),
      json: async () => ({
        error: { code: "rate_limited", message: "too many requests; retry later", retryable: true },
      }),
    });
    const client = new ModelVetoApiClient({ fetchImpl: fetchMock as unknown as typeof fetch });
    await expect(client.getPolicies()).rejects.toMatchObject({
      code: "rate_limited",
      status: 429,
      retryable: true,
      retryAfterSeconds: 7,
    });
  });

  it("parses Retry-After as seconds or an HTTP date, and rejects junk", () => {
    expect(parseRetryAfter("12")).toBe(12);
    expect(parseRetryAfter(new Date(10_000 + 5_000).toUTCString(), 10_000)).toBe(5);
    expect(parseRetryAfter("soon")).toBeUndefined();
    expect(parseRetryAfter(null)).toBeUndefined();
  });

  it("parses structured ErrorEnvelope responses into ModelVetoApiError", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({
        error: {
          code: "not_found",
          message: "Model revision not ingested",
          retryable: false,
        },
      }),
    });

    const client = new ModelVetoApiClient({
      baseUrl: "http://localhost:8000/api",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    await expect(client.getPolicies()).rejects.toMatchObject({
      name: "ModelVetoApiError",
      code: "not_found",
      message: "Model revision not ingested",
      retryable: false,
      status: 404,
    });
  });

  it("calls /audit/model with POST JSON payload", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        decision_id: "dec:1",
        verdict: "PASS",
        approved: true,
        subject: {
          revision_id: "hf:org/m@1111111111111111111111111111111111111111",
          application_id: null,
          slot_id: null,
          artifact_ids: [],
        },
        policy_id: "policy:strict-permissive@1",
        reasons: [],
        gaps: [],
        lineage: { nodes: [], edges: [], truncated: false },
        evidence_ids: [],
        engine_version: "0.1.0",
        evidence_set_sha256: null,
      }),
    });

    const client = new ModelVetoApiClient({
      baseUrl: "/api",
      fetchImpl: fetchMock as unknown as typeof fetch,
    });

    const res = await client.auditModel({
      repo_id: "org/m",
      policy_id: "policy:strict-permissive@1",
    });

    expect(res.verdict).toBe("PASS");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/audit/model",
      expect.objectContaining({ method: "POST" }),
    );
    expect(ModelVetoApiError).toBeDefined();
  });
});
