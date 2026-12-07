# Handoff — Antigravity — MV-017 Live Integration & Hosted Demo

- **Agent:** Antigravity
- **Task ID(s):** MV-017 (complete live frontend integration), MV-018, MV-027 (hosted demo config), MV-028 (browser WASM workbench)
- **Branch:** `agent/antigravity-ui`
- **Worktree:** `../worktrees/antigravity-ui`
- **Starting commit:** `bf46802` (merged `main` at `59507fe`)
- **Ending commit:** pending commit in this session (recorded right after commit)
- **Date/time (IST):** 2026-12-06 16:11

## Objective
Integrate the React frontend with Claude's FastAPI service (`MV-019`, `mv-api/0.2`) end-to-end across `AUDIT → EXPLAIN → REPLACE → VERIFY`, polish the browser Relate WASM workbench, prepare hosted demo configuration, and verify everything with Playwright E2E tests against the live backend + Vite + Chromium.

## Actual changes
- Synced `frontend/src/contracts/models.ts` and `frontend/src/api/client.ts` with `mv-api/0.2` (`HealthResponse.corpus`, `ArtifactSummary`, `ModelDetailResponse`, `ImpactEntry`, `ExportCertificateResponse`, `getEvidence`, `getImpact`, `getLineage` with `policy_id`).
- Added Vite `/api` proxy in `frontend/vite.config.ts` and `frontend/.env.example` (`VITE_API_BASE_URL`).
- Wired `WorkflowWorkspace.tsx` to all live FastAPI endpoints:
  - `GET /api/health` + `GET /api/policies`
  - Quick-select presets for OneLLM, DeepSeek-Llama, DeepSeek-Qwen, Gemma-2B-Uncensored, `app:demo-local-assistant`, and `app:synthetic-support-bot`
  - `POST /api/audit/model` and `POST /api/audit/project` with automatic `GET /api/models/{revision_id}` hydration for every `ModelRevision` in `LineageGraph` (populating `EvidenceInspector` and live `EvidenceComparisonPanel` card-vs-GGUF rows)
  - `POST /api/replacements/find` and `POST /api/replacements/simulate` (displaying `RollbackCheck`)
  - `POST /api/certificates/export` and `POST /api/certificates/verify`
- Upgraded `WasmWorkbenchPanel.tsx` with a responsive `loading_wasm` indicator (~7.3 MB `relate_bg.wasm`) and an inspectable Cypher query editor/preset selector (`Q_ANCESTRY_V1`, `Q_CYCLES_V1`, `Q_ALL_REVS`).
- Added `frontend/tests/browser/e2e_live_backend.mjs` (`npm run test:e2e`) testing the live FastAPI backend (`uvicorn` over `.tmp/demo.rl`) + Vite + headless Chromium (`msedge`) and capturing 4 screenshots in `frontend/screenshots/`.

## Files created / modified
- `frontend/package.json` — added `test:e2e`
- `frontend/.env.example` — hosted API URL template
- `frontend/vite.config.ts` — `/api` dev proxy
- `frontend/src/contracts/models.ts`, `frontend/src/api/client.ts` — `mv-api/0.2` sync
- `frontend/src/components/WasmWorkbenchPanel.tsx` — inspectable Cypher & WASM loading state
- `frontend/src/components/WorkflowWorkspace.tsx` — complete live `AUDIT → EXPLAIN → REPLACE → VERIFY` integration
- `frontend/src/components/__tests__/WorkflowWorkspace.test.tsx` — updated API mock
- `frontend/tests/browser/wasm_and_ui.mjs`, `frontend/tests/browser/e2e_live_backend.mjs` — Playwright browser & live E2E tests
- `frontend/screenshots/01-live-project-block.png`, `02-live-simulation-rollback.png`, `03-live-certificate-verified.png`, `04-real-evidence-wasm.png`

## Commands executed
```sh
git merge main
cd backend && .\.venv\Scripts\python.exe -m app.cli init-synthetic --store ../.tmp/demo.rl --force
cd frontend && npm run lint
cd frontend && npm test
cd frontend && npm run build
cd frontend && npm run test:browser
cd frontend && npm run test:e2e
```

## Test results
| Command | Result (actual) |
|---|---|
| `npm run lint` | Passed (0 errors, 0 warnings) |
| `npm test` | 3 test files passed, 7 tests passed |
| `npm run build` | Passed (`tsc -b && vite build`, 769ms) |
| `npm run test:browser` | Passed (`PASS: Chromium browser WASM + UI verification succeeded.`, exit 0; tests offline `vite preview` + Web Worker WASM + `SYNTHETIC FIXTURE` mode) |
| `npm run test:e2e` | Passed (`PASS: Live FastAPI + Vite + Browser WASM E2E test succeeded.`, exit 0; tests live `uvicorn` + `.tmp/demo.rl` health, `BLOCK` project audit, `BLOCK -> PASS` simulation with `restored: true`, certificate export + `VERIFIED` offline check, `BLOCK` model audit, 404 `not_found` envelope, and OneLLM WASM Cypher) |

## Unverified assumptions / Known limitations
- Live E2E ran against the synthetic `.tmp/demo.rl` store because Codex's raw `.tmp/codex-cache/` is gitignored and not present in `worktrees/antigravity-ui`; once `data/modelveto.rl` (real corpus) is generated on `main`, `uvicorn` can point `MODELVETO_STORE` directly at it with zero frontend changes.
- Hosted deployment is configured (`VITE_API_BASE_URL` + static `dist/` + `Real Evidence + Browser WASM` offline fallback) but not deployed to an external cloud host in this local session.

## Blockers
- None on the frontend. Remaining project-level items are `data/modelveto.rl` canonical store generation (coordinator) and `B-004` (real foundation-root `org_attestation` source).

## Proposed updates for the coordinator
- TASKS: `MV-017 → REVIEW`, `MV-018 → REVIEW`, `MV-027 → DONE` (config & offline fallback ready), `MV-028 → DONE` (Chromium WASM workbench verified).

## Next recommended action
- Coordinator reviews `agent/antigravity-ui` and merges to `main`; run `npm run test:e2e` against `data/modelveto.rl` once generated.
