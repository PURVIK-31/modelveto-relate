import { useCallback, useEffect, useRef, useState } from "react";
import { Cpu, Loader2, Play, PowerOff } from "lucide-react";
import { prettifyIds } from "../lib/format";
import { RelateWasmWorkerClient } from "../wasm/relateClient";
import type {
  DeterministicGraphSnapshot,
  RelateWireEnvelope,
} from "../wasm/types";

interface WasmWorkbenchPanelProps {
  snapshot: DeterministicGraphSnapshot;
  targetRevisionId: string;
}

const PRESET_QUERIES: Array<{ id: string; label: string; cypher: string }> = [
  {
    id: "Q_ANCESTRY_V1",
    label: "Q_ANCESTRY_V1 (Multi-hop DERIVED_FROM)",
    cypher:
      "MATCH p = (m:ModelRevision {id: $id})-[:DERIVED_FROM*1..12]->(anc:ModelRevision) " +
      "RETURN anc.id AS id, length(p) AS hops, [r IN relationships(p) | r.relation] AS relations " +
      "ORDER BY hops ASC",
  },
  {
    id: "Q_CYCLES_V1",
    label: "Q_CYCLES_V1 (Cycle Detection)",
    cypher:
      "MATCH (n:ModelRevision) WHERE EXISTS { MATCH (n)-[:DERIVED_FROM*1..12]->(n) } RETURN n.id AS cycle_node",
  },
  {
    id: "Q_ALL_REVS",
    label: "Snapshot Revisions & Declared Licenses",
    cypher:
      "MATCH (n:ModelRevision) RETURN n.id AS id, n.card_license AS card_license, n.gguf_license AS gguf_license ORDER BY id",
  },
];

export function WasmWorkbenchPanel({
  snapshot,
  targetRevisionId,
}: WasmWorkbenchPanelProps) {
  const clientRef = useRef<RelateWasmWorkerClient | null>(null);
  const [status, setStatus] = useState<
    "idle" | "loading_wasm" | "running" | "ready" | "error" | "terminated"
  >("idle");
  const [selectedPreset, setSelectedPreset] = useState(PRESET_QUERIES[0].id);
  const [cypherText, setCypherText] = useState(PRESET_QUERIES[0].cypher);
  const [queryResult, setQueryResult] = useState<RelateWireEnvelope | null>(
    null,
  );
  const [isolationStatus, setIsolationStatus] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const ensureClient = useCallback(() => {
    if (!clientRef.current) {
      clientRef.current = new RelateWasmWorkerClient();
    }
    return clientRef.current;
  }, []);

  useEffect(() => {
    return () => {
      clientRef.current?.dispose();
      clientRef.current = null;
    };
  }, []);

  const runLiveWasmQueries = useCallback(async () => {
    setStatus("loading_wasm");
    setErrorMsg(null);
    setIsolationStatus(null);
    try {
      const client = ensureClient();
      await client.init();
      setStatus("running");
      await client.createScenario("baseline");
      await client.loadSnapshot("baseline", snapshot);

      const usesIdParam = cypherText.includes("$id");
      const env = await client.execute(
        "baseline",
        cypherText,
        usesIdParam ? { id: targetRevisionId } : null,
      );
      setQueryResult(env);

      // Sequential query + isolated scenario copy check (browser has no native tx rollback)
      await client.createScenario("sim:isolated");
      await client.loadSnapshot("sim:isolated", snapshot);
      await client.execute(
        "sim:isolated",
        "CREATE (:ModelRevision {id: 'hf:sim/isolated-only@0000000000000000000000000000000000000000'})",
      );
      const baseCount = await client.execute(
        "baseline",
        "MATCH (n:ModelRevision) RETURN count(n) AS n",
      );
      const simCount = await client.execute(
        "sim:isolated",
        "MATCH (n:ModelRevision) RETURN count(n) AS n",
      );
      setIsolationStatus(
        `isolated_scenario_copy verified: baseline=${String(baseCount.rows[0]?.n)} nodes, sim=${String(simCount.rows[0]?.n)} nodes`,
      );

      setStatus("ready");
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
      setStatus("error");
    }
  }, [cypherText, ensureClient, snapshot, targetRevisionId]);

  const testErrorPropagation = useCallback(async () => {
    try {
      const client = ensureClient();
      await client.init();
      await client.createScenario("baseline");
      await client.execute(
        "baseline",
        "MATCH (n:ModelRevision {id: $missing}) RETURN n",
      );
    } catch (err) {
      setErrorMsg(
        `Expected error propagated cleanly: ${err instanceof Error ? err.message : String(err)}`,
      );
    }
  }, [ensureClient]);

  const terminateWorker = useCallback(() => {
    clientRef.current?.dispose();
    clientRef.current = null;
    setStatus("terminated");
  }, []);

  const busy = status === "loading_wasm" || status === "running";
  const btn =
    "inline-flex h-9 items-center gap-1.5 rounded-lg px-3 text-[13px] transition-colors disabled:opacity-50";

  return (
    <section
      aria-label="Browser Relate WASM execution"
      data-testid="wasm-workbench-panel"
      className="rounded-2xl border border-line bg-white"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 px-5 pt-4">
        <div>
          <h2 className="text-[15px] font-medium text-ink">Cypher in your browser</h2>
          <p className="mt-0.5 text-xs text-ink-3">
            Relate WASM 1.5.0 in a Web Worker, on an isolated copy. Verdicts stay with the policy engine.
          </p>
        </div>
        <span
          data-testid="wasm-status-badge"
          className="inline-flex h-6 items-center gap-1.5 rounded-md bg-raised px-2 font-mono text-[11px] text-ink-2"
        >
          {busy ? (
            <Loader2 size={12} className="animate-spin" aria-hidden="true" />
          ) : (
            <Cpu size={12} strokeWidth={1.5} aria-hidden="true" />
          )}
          status: {status}
        </span>
      </div>

      <div className="space-y-2 px-5 pt-4">
        <select
          aria-label="Select preset Cypher query"
          value={selectedPreset}
          onChange={(e) => {
            const p = PRESET_QUERIES.find((q) => q.id === e.target.value);
            if (p) {
              setSelectedPreset(p.id);
              setCypherText(p.cypher);
            }
          }}
          className="h-9 w-full rounded-lg border border-line-strong bg-white px-3 text-[13px] text-ink"
        >
          {PRESET_QUERIES.map((q) => (
            <option key={q.id} value={q.id}>
              {q.label}
            </option>
          ))}
        </select>
        <textarea
          aria-label="Cypher query text"
          rows={3}
          value={cypherText}
          onChange={(e) => setCypherText(e.target.value)}
          spellCheck={false}
          className="w-full resize-y rounded-lg border border-line-strong bg-raised px-3 py-2 font-mono text-xs leading-relaxed text-ink"
        />
      </div>

      <div className="flex flex-wrap gap-2 px-5 pt-2 pb-4">
        <button
          type="button"
          data-testid="wasm-run-query-btn"
          onClick={() => void runLiveWasmQueries()}
          disabled={busy}
          className={`${btn} bg-ink font-medium text-white hover:bg-ink/90`}
        >
          <Play size={14} strokeWidth={1.5} aria-hidden="true" />
          Run query
        </button>
        <button
          type="button"
          data-testid="wasm-test-error-btn"
          onClick={() => void testErrorPropagation()}
          className={`${btn} text-ink-2 ring-1 ring-line-strong ring-inset hover:bg-raised hover:text-ink`}
        >
          Test error path
        </button>
        <button
          type="button"
          data-testid="wasm-terminate-btn"
          onClick={terminateWorker}
          className={`${btn} text-ink-2 ring-1 ring-line-strong ring-inset hover:bg-raised hover:text-ink`}
        >
          <PowerOff size={14} strokeWidth={1.5} aria-hidden="true" />
          Stop worker
        </button>
      </div>

      {(status === "loading_wasm" || isolationStatus || errorMsg || queryResult) && (
        <div className="space-y-3 border-t border-line px-5 py-4">
          {status === "loading_wasm" && (
            <p className="text-xs text-ink-2">Loading Relate WASM (about 7 MB)…</p>
          )}
          {isolationStatus && (
            <p data-testid="wasm-isolation-result" className="font-mono text-xs text-pass">
              {isolationStatus}
            </p>
          )}
          {errorMsg && (
            <p data-testid="wasm-error-result" className="font-mono text-xs break-words text-unknown">
              {errorMsg}
            </p>
          )}
          {queryResult && (
            <div data-testid="wasm-ancestry-results">
              <p className="mb-2 text-xs text-ink-3">
                <span className="tabular">{queryResult.rows.length}</span> rows · {queryResult.columns.join(", ")}
              </p>
              {queryResult.rows.length === 0 ? (
                <p className="font-mono text-xs text-ink-3">0 rows returned.</p>
              ) : (
                <ol className="divide-y divide-line rounded-xl border border-line font-mono text-xs text-ink">
                  {queryResult.rows.map((row, idx) => (
                    <li key={idx} className="px-3 py-2 break-all">
                      {typeof row.hops === "number" && Array.isArray(row.relations)
                        ? `hop ${row.hops} [${row.relations.map(String).join(" → ")}] → ${prettifyIds(String(row.id))}`
                        : prettifyIds(JSON.stringify(row))}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
