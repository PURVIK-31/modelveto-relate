import init, { RelateDb } from "@relate/relate-wasm";
import wasmUrl from "@relate/relate-wasm/relate_bg.wasm?url";
import { isWasmTrap } from "@relate/relate-wasm/trap.js";
import type {
  RelateWireEnvelope,
  RelateWorkerRequest,
  RelateWorkerResponse,
} from "./types";

let initialized = false;
const scenarios = new Map<string, RelateDb>();

async function ensureInit(): Promise<void> {
  if (!initialized) {
    await init(wasmUrl);
    initialized = true;
  }
}

function getScenario(scenarioId: string): RelateDb {
  const db = scenarios.get(scenarioId);
  if (!db) {
    throw new Error(`Scenario "${scenarioId}" does not exist.`);
  }
  return db;
}

function parseEnvelope(raw: string): RelateWireEnvelope {
  const parsed = JSON.parse(raw) as RelateWireEnvelope;
  if (parsed.error) {
    throw new Error(parsed.error);
  }
  return parsed;
}

async function handleRequest(
  req: RelateWorkerRequest,
): Promise<RelateWorkerResponse> {
  try {
    await ensureInit();

    switch (req.op) {
      case "init": {
        return { id: req.id, ok: true, data: { initialized: true } };
      }
      case "createScenario": {
        const existing = scenarios.get(req.scenarioId);
        if (existing) {
          existing.free();
        }
        scenarios.set(req.scenarioId, new RelateDb());
        return {
          id: req.id,
          ok: true,
          data: { scenarioId: req.scenarioId, mode: "isolated_scenario_copy" },
        };
      }
      case "dropScenario": {
        const existing = scenarios.get(req.scenarioId);
        if (existing) {
          existing.free();
          scenarios.delete(req.scenarioId);
        }
        return { id: req.id, ok: true, data: { dropped: req.scenarioId } };
      }
      case "loadSnapshot": {
        const db = getScenario(req.scenarioId);
        db.reset();
        const results: RelateWireEnvelope[] = [];
        for (const stmt of req.snapshot.statements) {
          const paramsJson = stmt.params ? JSON.stringify(stmt.params) : null;
          results.push(parseEnvelope(db.execute(stmt.cypher, paramsJson)));
        }
        return {
          id: req.id,
          ok: true,
          data: { statementsExecuted: results.length },
        };
      }
      case "execute": {
        const db = getScenario(req.scenarioId);
        const paramsJson = req.params ? JSON.stringify(req.params) : null;
        const envelope = parseEnvelope(db.execute(req.query, paramsJson));
        return { id: req.id, ok: true, data: envelope };
      }
    }
  } catch (err) {
    const trap = isWasmTrap(err);
    const message = err instanceof Error ? err.message : String(err);
    return {
      id: req.id,
      ok: false,
      error: {
        message,
        isTrap: trap,
        kind: trap ? "wasm_trap" : "cypher_error",
      },
    };
  }
}

// Serialize all worker operations sequentially to guarantee deterministic ordering.
let queue: Promise<void> = Promise.resolve();

self.onmessage = (event: MessageEvent<RelateWorkerRequest>) => {
  const req = event.data;
  queue = queue.then(async () => {
    const response = await handleRequest(req);
    self.postMessage(response);
  });
};
