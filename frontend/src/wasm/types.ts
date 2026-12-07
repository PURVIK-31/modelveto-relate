export interface RelateWireEnvelope {
  columns: string[];
  columnTypes: string[];
  rows: Array<Record<string, unknown>>;
  stats: Record<string, number>;
  notifications: Array<Record<string, unknown>>;
  error: string | null;
}

export interface DeterministicGraphSnapshot {
  schemaVersion: string;
  synthetic: true;
  statements: Array<{
    cypher: string;
    params?: Record<string, unknown>;
  }>;
}

export type RelateWorkerRequest =
  | { id: number; op: "init" }
  | { id: number; op: "createScenario"; scenarioId: string }
  | { id: number; op: "dropScenario"; scenarioId: string }
  | {
      id: number;
      op: "loadSnapshot";
      scenarioId: string;
      snapshot: DeterministicGraphSnapshot;
    }
  | {
      id: number;
      op: "execute";
      scenarioId: string;
      query: string;
      params?: Record<string, unknown> | null;
    };

export type RelateWorkerResponse =
  | { id: number; ok: true; data: unknown }
  | {
      id: number;
      ok: false;
      error: {
        message: string;
        isTrap: boolean;
        kind: "cypher_error" | "wasm_trap" | "worker_error";
      };
    };

export interface WasmSpikeSummary {
  packageVersion: string;
  wasmInitialized: boolean;
  workerSupported: boolean;
  nativeTransactionRollbackSupported: false;
  nativeRlLoadingSupported: false;
  simulationIsolationMode: "isolated_scenario_copy";
}
