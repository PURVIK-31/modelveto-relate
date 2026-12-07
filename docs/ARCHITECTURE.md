# ModelVeto Architecture

Status: **PROPOSED** foundation architecture (2026-12-06). Nothing below is implemented except where marked.

## 1. Component view
```
                 ┌──────────── surfaces (thin; no reasoning) ────────────┐
 coding agent ── │ MCP server (stdio)   CLI gate (exit codes)   REST API │ ── React UI (Vite)
                 └───────────────┬───────────────────────────────────────┘
                                 │ service layer (Python)
     ┌───────────────┬───────────┼──────────────┬────────────────┬──────────────────┐
     │ ingestion     │ evidence  │ graph        │ policy         │ simulation       │ certificates
     │ HF Hub client │ reconcile │ Relate       │ pure evaluator │ native tx +      │ export + offline
     │ GGUF bridge   │ claims,   │ adapter,     │ PASS/BLOCK/    │ rollback +       │ verifier (same
     │ (Node subproc)│ conflicts,│ Cypher query │ UNKNOWN        │ logical restore  │ evaluator)
     │ cache         │ gaps      │ templates    │                │ check            │
     └───────┬───────┴─────┬─────┴──────┬───────┴────────────────┴──────────────────┘
             │             │            │ single writer, one owner thread
      data/cache/     data/evidence/  data/modelveto.rl (Relate single-file store)
```

## 2. Module map and owners
| Path | Responsibility | Owner |
|---|---|---|
| `backend/app/contracts/` | Shared Pydantic types (verdicts, evidence, claims, results). Contract. | Claude |
| `backend/app/graph/` | Relate connection management, schema/constraints, parameterized query templates | Claude |
| `backend/app/ingestion/` | HF Hub client (bounded, cached, revision-pinned), crawl planner, GGUF bridge caller | Codex |
| `backend/app/evidence/` | Evidence records → claims/gaps/conflicts; license normalization inputs | Claude (Codex: parsers/normalization data) |
| `backend/app/policy/` | Policy loading, normalization table, pure evaluator | Claude |
| `backend/app/simulation/` | Candidate generation/ranking, transactional replacement, rollback verification | Claude |
| `backend/app/certificates/` | Bundle export, canonical hashing, offline verifier | Claude (Codex: adversarial tests) |
| `backend/app/api/` | FastAPI routes; single graph worker thread | Claude |
| `backend/app/mcp/` | ModelVeto MCP server | Claude |
| `backend/app/cli/` | `modelveto` CLI | Claude |
| `tools/gguf-reader/` | Node bridge around `@huggingface/gguf` | Codex |
| `frontend/` | React UI | Antigravity |
| `tests/integration`, `tests/evaluation` | Cross-component and evaluation suites | Codex (Claude reviews) |

## 3. Key flows
**Ingest** (offline-capable after first run): seed list → Hub API `GET /api/models/{repo}` (pinned `sha`) →
card/config/adapter_config/LICENSE fetched at `/resolve/<sha>/…` → GGUF headers via bridge → immutable evidence
records (cache + `data/evidence/`) → graph writer upserts repos/revisions/artifacts, creates evidence, claims, gaps,
materializes `DERIVED_FROM` from claims → recursive parent resolution with depth/concurrency bounds and cycle checks.

**Audit:** load closure via Cypher (bounded) → build evaluation input → pure evaluator → `AuditResult` with
lineage subgraph, cited evidence, gaps → optional persisted `DependencyDecision`.

**Replace:** candidates = structured filter (task, architecture, param budget, format) + graph constraints
(closure license claims, gaps) → deterministic ranking → for chosen candidate: snapshot logical slot state →
`conn.autocommit = False` → swap `(slot)-[:USES]->` edge → re-run all affected slot/project checks → capture →
`conn.rollback()` in `finally` → re-read logical state and assert equality with the snapshot (and that the
intermediate state differed). File hash comparison is an extra check only, never the sole one.

**Verify:** bundle → hash checks → closure re-derived from evidence → same evaluator → compare.

## 4. Process and concurrency model (based on verified Relate behavior)
- A Relate connection is bound to the thread that opened it (`relate.threadsafety == 1`). The API owns one writer
  connection on a dedicated single-thread executor; all graph calls are submitted to it.
- A `.rl` store has one writer and cannot be opened read-only by another process while it is written. CLI/MCP
  invocations that run while the API holds the store must either call the API or work on a scratch copy made with
  `relate clone` (copy taken from a closed store). MV-011/MV-014 finalize this.
- Simulation transactions are always rolled back; MCP never persists mutations by default.

## 5. Threat model (summary)
| Threat | Mitigation |
|---|---|
| Prompt injection in model cards/READMEs reaching agents | Content stored as data fields; MCP returns structured fields; agents instructed to treat as data |
| Malicious metadata (huge fields, path traversal, YAML bombs) | Size caps, safe YAML loader, path normalization, field truncation with flags |
| Full-weight download via ignored Range header | Bridge requires HTTP 206 + Content-Range; streaming byte cap; timeouts (see MEMORY M-005) |
| SSRF via metadata-provided URLs | Only constructed HF URLs fetched; redirects restricted to HF/CDN hosts |
| Arbitrary Cypher | Only engine-authored parameterized templates; certificates never supply executable queries |
| Code execution from repos | Never import/execute repo code; no `trust_remote_code`; no pickle loading |
| Bundle forgery | Integrity + recomputation only; documented lack of source authentication; optional refetch (P1) |
| Secrets leakage | `.env` gitignored; no tokens required; HF token optional and never logged |
| Concurrent store corruption | Single writer; per-worktree scratch stores; coordinator-only regeneration of `data/modelveto.rl` |

## 6. Deployment (target)
Local: `uv sync` + `npm ci` + `uvicorn` + `vite`. Judges: clone → setup script → tests → open UI → replay bundle with
CLI. Hosted demo is P1. Browser WASM is P2 and would run a JSON snapshot in a worker, clearly labeled as a browser
simulation, not native rollback.
