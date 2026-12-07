import type {
  DeterministicGraphSnapshot,
  RelateWireEnvelope,
  RelateWorkerRequest,
  RelateWorkerResponse,
} from "./types";

interface PendingRequest {
  resolve: (data: unknown) => void;
  reject: (err: Error) => void;
}

/**
 * Main-thread client for the Relate WASM Web Worker.
 * Serializes sequential queries and isolates simulation scenarios as separate
 * in-memory RelateDb copies (browser WASM does not expose native .rl files or
 * explicit transaction rollback).
 */
export class RelateWasmWorkerClient {
  private worker: Worker;
  private nextId = 1;
  private pending = new Map<number, PendingRequest>();
  private queue: Promise<unknown> = Promise.resolve();

  constructor(workerFactory?: () => Worker) {
    this.worker = workerFactory
      ? workerFactory()
      : new Worker(new URL("./relateWorker.ts", import.meta.url), {
          type: "module",
        });

    this.worker.onmessage = (event: MessageEvent<RelateWorkerResponse>) => {
      const msg = event.data;
      const entry = this.pending.get(msg.id);
      if (!entry) return;
      this.pending.delete(msg.id);

      if (msg.ok) {
        entry.resolve(msg.data);
      } else {
        const err = new Error(
          `[${msg.error.kind}] ${msg.error.message}`,
        ) as Error & { isTrap?: boolean; kind?: string };
        err.isTrap = msg.error.isTrap;
        err.kind = msg.error.kind;
        entry.reject(err);
      }
    };

    this.worker.onerror = (event: ErrorEvent) => {
      const err = new Error(event.message || "Relate WASM worker failed");
      for (const entry of this.pending.values()) {
        entry.reject(err);
      }
      this.pending.clear();
    };
  }

  private send<T>(
    payload:
      | { op: "init" }
      | { op: "createScenario"; scenarioId: string }
      | { op: "dropScenario"; scenarioId: string }
      | {
          op: "loadSnapshot";
          scenarioId: string;
          snapshot: DeterministicGraphSnapshot;
        }
      | {
          op: "execute";
          scenarioId: string;
          query: string;
          params?: Record<string, unknown> | null;
        },
  ): Promise<T> {
    const task = this.queue.then(
      () =>
        new Promise<T>((resolve, reject) => {
          const id = this.nextId++;
          this.pending.set(id, {
            resolve: (data) => resolve(data as T),
            reject,
          });
          this.worker.postMessage({ id, ...payload } as RelateWorkerRequest);
        }),
    );
    this.queue = task.catch(() => undefined);
    return task;
  }

  init(): Promise<{ initialized: boolean }> {
    return this.send({ op: "init" });
  }

  createScenario(
    scenarioId: string,
  ): Promise<{ scenarioId: string; mode: string }> {
    return this.send({ op: "createScenario", scenarioId });
  }

  dropScenario(scenarioId: string): Promise<{ dropped: string }> {
    return this.send({ op: "dropScenario", scenarioId });
  }

  loadSnapshot(
    scenarioId: string,
    snapshot: DeterministicGraphSnapshot,
  ): Promise<{ statementsExecuted: number }> {
    return this.send({ op: "loadSnapshot", scenarioId, snapshot });
  }

  execute(
    scenarioId: string,
    query: string,
    params?: Record<string, unknown> | null,
  ): Promise<RelateWireEnvelope> {
    return this.send({ op: "execute", scenarioId, query, params });
  }

  dispose(): void {
    this.worker.terminate();
    for (const entry of this.pending.values()) {
      entry.reject(new Error("Relate WASM worker disposed"));
    }
    this.pending.clear();
  }
}
