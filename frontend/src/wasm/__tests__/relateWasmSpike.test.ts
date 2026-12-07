import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { Worker as NodeWorker } from "node:worker_threads";
import { describe, expect, it } from "vitest";
import init, { RelateDb } from "@relate/relate-wasm";
import { isWasmTrap } from "@relate/relate-wasm/trap.js";
import { RelateWasmWorkerClient } from "../relateClient";
import type {
  DeterministicGraphSnapshot,
  RelateWireEnvelope,
} from "../types";

const WASM_PATH = resolve(
  process.cwd(),
  "node_modules/@relate/relate-wasm/relate_bg.wasm",
);

const SYNTHETIC_SNAPSHOT: DeterministicGraphSnapshot = {
  schemaVersion: "mv-graph/0.1",
  synthetic: true,
  statements: [
    {
      cypher:
        "CREATE CONSTRAINT rev_id IF NOT EXISTS FOR (n:ModelRevision) REQUIRE n.id IS UNIQUE",
    },
    {
      cypher:
        "CREATE (app:Application {id: $appId, name: $appName, synthetic: true}) " +
        "CREATE (slot:DependencySlot {id: $slotId, name: 'chat', task: 'text-generation'}) " +
        "CREATE (app)-[:HAS_SLOT]->(slot)",
      params: {
        appId: "app:synthetic-demo",
        appName: "SYNTHETIC FIXTURE App",
        slotId: "slot:synthetic-demo/chat",
      },
    },
    {
      cypher:
        "CREATE (r0:ModelRevision {id: 'hf:org/root-base@1111111111111111111111111111111111111111', repo_id: 'org/root-base', resolved: true}) " +
        "CREATE (r1:ModelRevision {id: 'hf:org/mid-finetune@2222222222222222222222222222222222222222', repo_id: 'org/mid-finetune', resolved: true}) " +
        "CREATE (r2:ModelRevision {id: 'hf:org/leaf-quant@3333333333333333333333333333333333333333', repo_id: 'org/leaf-quant', resolved: true}) " +
        "CREATE (cand:ModelRevision {id: 'hf:org/permissive-alt@4444444444444444444444444444444444444444', repo_id: 'org/permissive-alt', resolved: true}) " +
        "CREATE (r2)-[:DERIVED_FROM {relation: 'quantized', claim_ids: ['ac:1'], parent_basis: 'pinned_by_source'}]->(r1) " +
        "CREATE (r1)-[:DERIVED_FROM {relation: 'finetune', claim_ids: ['ac:2'], parent_basis: 'pinned_by_source'}]->(r0)",
    },
    {
      cypher:
        "MATCH (slot:DependencySlot {id: $slotId}), (r2:ModelRevision {id: $revId}) " +
        "CREATE (slot)-[:USES]->(r2)",
      params: {
        slotId: "slot:synthetic-demo/chat",
        revId:
          "hf:org/leaf-quant@3333333333333333333333333333333333333333",
      },
    },
  ],
};

function parseOk(raw: string): RelateWireEnvelope {
  const env = JSON.parse(raw) as RelateWireEnvelope;
  expect(env.error).toBeNull();
  return env;
}

describe("@relate/relate-wasm 1.5.0 capability spike", () => {
  it("initializes WASM, loads deterministic snapshot, runs multi-hop Cypher, propagates errors, and isolates scenario copies", async () => {
    const wasmBytes = readFileSync(WASM_PATH);
    await init({ module_or_path: wasmBytes });

    // 1. Sequential query handling & deterministic snapshot load
    const baselineDb = new RelateDb();
    for (const stmt of SYNTHETIC_SNAPSHOT.statements) {
      const paramsJson = stmt.params ? JSON.stringify(stmt.params) : null;
      parseOk(baselineDb.execute(stmt.cypher, paramsJson));
    }

    // 2. Actual multi-hop Cypher query (Q_ANCESTRY_V1 shape)
    const ancestryEnv = parseOk(
      baselineDb.execute(
        "MATCH p = (m:ModelRevision {id: $id})-[:DERIVED_FROM*1..12]->(anc:ModelRevision) " +
          "RETURN anc.id AS id, length(p) AS hops, [r IN relationships(p) | r.relation] AS relations " +
          "ORDER BY hops ASC",
        JSON.stringify({
          id: "hf:org/leaf-quant@3333333333333333333333333333333333333333",
        }),
      ),
    );
    expect(ancestryEnv.rows).toEqual([
      {
        id: "hf:org/mid-finetune@2222222222222222222222222222222222222222",
        hops: 1,
        relations: ["quantized"],
      },
      {
        id: "hf:org/root-base@1111111111111111111111111111111111111111",
        hops: 2,
        relations: ["quantized", "finetune"],
      },
    ]);

    // 3. Error propagation (syntax error, ParameterMissing, unique constraint)
    const syntaxErr = JSON.parse(
      baselineDb.execute("MATCH (n RETURN n", null),
    ) as RelateWireEnvelope;
    expect(syntaxErr.error).toBeTruthy();

    const missingParamErr = JSON.parse(
      baselineDb.execute("MATCH (n:ModelRevision {id: $missing}) RETURN n", null),
    ) as RelateWireEnvelope;
    expect(missingParamErr.error).toMatch(/ParameterMissing/i);

    const dupConstraintErr = JSON.parse(
      baselineDb.execute(
        "CREATE (:ModelRevision {id: 'hf:org/root-base@1111111111111111111111111111111111111111'})",
        null,
      ),
    ) as RelateWireEnvelope;
    expect(dupConstraintErr.error).toBeTruthy();
    expect(isWasmTrap(new Error(dupConstraintErr.error ?? ""))).toBe(false);

    // 4. Isolation of alternative simulation scenarios (isolated scenario copy)
    const simDb = new RelateDb();
    for (const stmt of SYNTHETIC_SNAPSHOT.statements) {
      const paramsJson = stmt.params ? JSON.stringify(stmt.params) : null;
      parseOk(simDb.execute(stmt.cypher, paramsJson));
    }

    parseOk(
      simDb.execute(
        "MATCH (slot:DependencySlot {id: $slotId})-[u:USES]->() DELETE u " +
          "WITH slot MATCH (cand:ModelRevision {id: $candId}) CREATE (slot)-[:USES]->(cand)",
        JSON.stringify({
          slotId: "slot:synthetic-demo/chat",
          candId:
            "hf:org/permissive-alt@4444444444444444444444444444444444444444",
        }),
      ),
    );

    const simSlot = parseOk(
      simDb.execute(
        "MATCH (:DependencySlot {id: $slotId})-[:USES]->(m:ModelRevision) RETURN m.id AS id",
        JSON.stringify({ slotId: "slot:synthetic-demo/chat" }),
      ),
    );
    const baselineSlot = parseOk(
      baselineDb.execute(
        "MATCH (:DependencySlot {id: $slotId})-[:USES]->(m:ModelRevision) RETURN m.id AS id",
        JSON.stringify({ slotId: "slot:synthetic-demo/chat" }),
      ),
    );

    expect(simSlot.rows[0]?.id).toBe(
      "hf:org/permissive-alt@4444444444444444444444444444444444444444",
    );
    expect(baselineSlot.rows[0]?.id).toBe(
      "hf:org/leaf-quant@3333333333333333333333333333333333333333",
    );

    simDb.free();
    baselineDb.free();
  });

  it("executes sequential queries in a worker thread with error propagation", async () => {
    // Use Node worker_threads to exercise real off-main-thread WASM execution
    const workerCode = `
      import { parentPort } from "node:worker_threads";
      import { readFileSync } from "node:fs";
      import init, { RelateDb } from "@relate/relate-wasm";

      let db = null;
      parentPort.on("message", async (msg) => {
        try {
          if (msg.op === "init") {
            const bytes = readFileSync(msg.wasmPath);
            await init({ module_or_path: bytes });
            db = new RelateDb();
            parentPort.postMessage({ id: msg.id, ok: true, data: { initialized: true } });
            return;
          }
          if (msg.op === "execute") {
            const env = JSON.parse(db.execute(msg.query, msg.params ? JSON.stringify(msg.params) : null));
            if (env.error) {
              parentPort.postMessage({ id: msg.id, ok: false, error: { message: env.error, isTrap: false, kind: "cypher_error" } });
            } else {
              parentPort.postMessage({ id: msg.id, ok: true, data: env });
            }
          }
        } catch (err) {
          parentPort.postMessage({ id: msg.id, ok: false, error: { message: String(err), isTrap: true, kind: "wasm_trap" } });
        }
      });
    `;

    const nodeWorker = new NodeWorker(workerCode, { eval: true });
    // Minimal Worker-like shim for RelateWasmWorkerClient
    const shimWorker = {
      onmessage: null as ((ev: MessageEvent) => void) | null,
      onerror: null as ((ev: ErrorEvent) => void) | null,
      postMessage: (data: unknown) => {
        if (
          typeof data === "object" &&
          data !== null &&
          (data as { op?: string }).op === "init"
        ) {
          nodeWorker.postMessage({ ...(data as object), wasmPath: WASM_PATH });
        } else {
          nodeWorker.postMessage(data);
        }
      },
      terminate: () => {
        void nodeWorker.terminate();
      },
    };
    nodeWorker.on("message", (data: unknown) => {
      shimWorker.onmessage?.({ data } as MessageEvent);
    });

    const client = new RelateWasmWorkerClient(
      () => shimWorker as unknown as Worker,
    );

    const initRes = await client.init();
    expect(initRes.initialized).toBe(true);

    // Sequential queries in flight at once
    const [r1, r2] = await Promise.all([
      client.execute("default", "RETURN 1 + 1 AS sum"),
      client.execute("default", "RETURN 'ok' AS status"),
    ]);
    expect(r1.rows[0]?.sum).toBe(2);
    expect(r2.rows[0]?.status).toBe("ok");

    await expect(
      client.execute("default", "INVALID CYPHER"),
    ).rejects.toThrow(/cypher_error/);

    client.dispose();
  });
});
