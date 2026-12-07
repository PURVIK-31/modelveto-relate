import { useEffect, useState } from "react";
import { ModelVetoApiClient, ModelVetoApiError } from "../api/client";
import type { HealthResponse, PolicySummary } from "../contracts/models";

/**
 * Health-check schedule while the backend wakes. Render's free tier can take about a minute
 * to start a sleeping service; this waits about 56 s in total, then stops and offers a manual retry.
 */
export const DEFAULT_CONNECT_DELAYS_MS = [0, 2000, 4000, 8000, 12000, 15000, 15000];

export type BackendState = "connecting" | "ready" | "unavailable";

export interface BackendConnection {
  state: BackendState;
  attempt: number;
  total: number;
  health: HealthResponse | null;
  policies: PolicySummary[];
  error: unknown;
  reconnect: () => void;
}

interface ConnectionSnapshot {
  state: BackendState;
  attempt: number;
  health: HealthResponse | null;
  policies: PolicySummary[];
  error: unknown;
}

const INITIAL: ConnectionSnapshot = { state: "connecting", attempt: 0, health: null, policies: [], error: null };

/**
 * Connects to the API with bounded retries: health first, then policies.
 * It honours Retry-After, and stops at once on a non-retryable answer.
 */
export function useBackendConnection(
  client: ModelVetoApiClient,
  enabled: boolean,
  delays: number[] = DEFAULT_CONNECT_DELAYS_MS,
): BackendConnection {
  const delaysKey = delays.join(",");
  const [snap, setSnap] = useState<ConnectionSnapshot>(INITIAL);
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!enabled) return;
    const schedule = delaysKey.split(",").map(Number);
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | undefined;

    const attempt = async (i: number) => {
      if (cancelled) return;
      setSnap((s) => ({ ...s, attempt: i + 1, state: s.state === "ready" ? "ready" : "connecting" }));
      try {
        const health = await client.getHealth();
        const policies = await client.getPolicies();
        if (!cancelled) setSnap({ state: "ready", attempt: i + 1, health, policies, error: null });
      } catch (err) {
        if (cancelled) return;
        // A non-retryable answer (for example 404) means the server is up but cannot serve: stop.
        const retryable =
          !(err instanceof ModelVetoApiError) || err.retryable || err.code === "network_error";
        if (!retryable || i + 1 >= schedule.length) {
          setSnap((s) => ({ ...s, state: "unavailable", error: err }));
          return;
        }
        const hinted =
          err instanceof ModelVetoApiError && err.retryAfterSeconds ? err.retryAfterSeconds * 1000 : 0;
        timer = setTimeout(() => void attempt(i + 1), Math.max(schedule[i + 1], hinted));
      }
    };

    timer = setTimeout(() => void attempt(0), schedule[0]);
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [client, enabled, delaysKey, nonce]);

  return {
    ...snap,
    total: delays.length,
    reconnect: () => {
      setSnap((s) => ({ ...s, state: "connecting", attempt: 0, error: null }));
      setNonce((n) => n + 1);
    },
  };
}
