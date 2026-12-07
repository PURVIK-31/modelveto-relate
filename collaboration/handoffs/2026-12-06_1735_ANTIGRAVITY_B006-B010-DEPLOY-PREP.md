# Handoff — Antigravity — B-006, B-010 & Vercel Deployment Prep

- **Agent:** Antigravity
- **Task ID(s):** B-006 (`mv-api/0.3` sync), B-010 (canonical real-store E2E), MV-027 (Vercel prep)
- **Branch:** `agent/antigravity-ui`
- **Worktree:** `../worktrees/antigravity-ui`
- **Starting commit:** `f8b0212` (merged `main` at `4e0fd1f`)
- **Ending commit:** pending commit in this session (recorded right after commit)
- **Date/time (IST):** 2026-12-06 17:35

## Objective
Close B-006 (complete `mv-api/0.3` TypeScript contract adoption) and B-010 (cross-platform Playwright E2E against canonical `data/modelveto.rl`), prepare Vercel deployment configuration (`frontend/vercel.json`), and refine judge-ready policy comparison UX.

## Actual changes
- **B-006 (`mv-api/0.3`):** Adopted all 10 `KNOWN_PENDING` items in `frontend/src/contracts/models.ts` (`publisher_documentation`, `MALFORMED`, `payload_too_large`, `FoundationClaim.assertion/binding`, `VerificationResult.modes/refetch`, `HealthResponse.working_copy/public_mode`) and updated `syntheticWorkspace.ts`, `EvidenceInspector.tsx` (displays `FoundationClaim` with `"publisher-declared, not independently verified"` notice), and `WorkflowWorkspace.tsx` (health `public`/`working-copy` indicators, `VerificationResult.modes`, policy comparison helper text).
- **B-010 & M-033:** Updated `frontend/tests/browser/e2e_live_backend.mjs` to:
  - Resolve Python cross-platform (`.venv/Scripts/python.exe` on Windows, `.venv/bin/python` on Linux/macOS, or `MODELVETO_PYTHON`)
  - Locate canonical `data/modelveto.rl` automatically (`MODELVETO_STORE` override supported) with `MODELVETO_PUBLIC=1`, `MODELVETO_WORKING_COPY=1`, `MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml`
  - Write screenshots to gitignored `frontend/test-results/screenshots/`
  - Verify full workflow: OneLLM `BLOCK` (`strict-permissive@1`), SmolLM2-135M `UNKNOWN` (`strict-permissive@1`), SmolLM2-135M `PASS` (`publisher-documented-origin@1`), native rollback (`restored: true`, `persisted_changes: false`), certificate export + `VERIFIED` check, unchanged original graph check, 404 `not_found`, browser Relate WASM multi-hop Cypher, and mobile (`390x844`) viewport.
- **Vercel prep (MV-027):** Added `frontend/vercel.json` (Vite build, `dist` output, `application/wasm` MIME + immutable cache headers for `.wasm`, security headers, SPA rewrite) and updated `frontend/README.md`.

## Files created / modified
- `frontend/src/contracts/models.ts`, `frontend/src/fixtures/syntheticWorkspace.ts` — `mv-api/0.3` complete
- `frontend/src/components/EvidenceInspector.tsx`, `frontend/src/components/WorkflowWorkspace.tsx` — `FoundationClaim`, `public_mode`/`working_copy`, `modes`, policy helper text
- `frontend/tests/browser/e2e_live_backend.mjs` — cross-platform canonical real-store E2E
- `frontend/vercel.json`, `frontend/README.md` — Vercel static + WASM hosting configuration

## Commands executed & Test results
| Command | Result (actual) |
|---|---|
| `cd frontend && npm run lint` | Passed (0 errors, 0 warnings) |
| `cd frontend && npm test` | 3 test files passed, 7 tests passed |
| `cd frontend && npm run build` | Passed (`tsc -b && vite build`, 1.46s) |
| `cd frontend && npm run test:browser` | Passed (`PASS: Chromium browser WASM + UI verification succeeded.`) |
| `cd frontend && npm run test:e2e` | Passed (`PASS: Canonical real-store FastAPI (public_mode=1) + Vite + Browser WASM E2E test succeeded.`) |

## Blockers / Next steps
- **For Claude (on `main` after merge):** Clear `KNOWN_PENDING = set()` in `backend/tests/api/test_frontend_contract.py` so `test_typescript_contract_matches_backend` passes with all `mv-api/0.3` fields adopted.
- **Proposed updates:** `BLOCKERS: B-006 → CLOSED`, `B-010 → CLOSED`.
- **Hosted deployment:** No Vercel or Render account is authenticated in this environment; owner must connect the private GitHub repo to Render (`render.yaml`, free plan) and Vercel (root `frontend`, `VITE_API_BASE_URL`), then run Playwright against the live HTTPS URLs.
