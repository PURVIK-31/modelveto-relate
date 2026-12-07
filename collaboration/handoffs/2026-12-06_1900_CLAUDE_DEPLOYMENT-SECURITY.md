# Handoff — Claude Code — deployment security hardening and publication cleanup (MV-019, MV-027, B-011)

- **Agent:** Claude Code (integration coordinator)
- **Task ID(s):** owner message "Deployment security approval"; MV-019 limits; MV-027 readiness; B-011 current files
- **Branch / worktree:** `agent/claude-backend` (code) · `main` (records)
- **Starting commit:** main `4e0fd1f` (tag `v0.1.0-mvp`, preserved) · **Ending:** this records commit
- **Date/time (IST):** 2026-12-06 19:00

## Actual changes
- `78116ed` `backend/app/api/limits.py` (rate limiter with untrusted forwarding headers, in-flight gate, certificate
  store); `main.py` wiring (explicit CORS, middleware order, deadlines, verify off-loop with byte cap, path scrubbing,
  cached health); `verify_bundle(max_bytes=)`; error code `rate_limited`; Dockerfile uvicorn limits; render.yaml hops;
  `scripts/check_deployment.py`; API_CONTRACT §4.1; DEPLOYMENT.md; tests `tests/api/test_public_limits.py`.
- `046f640` publication cleanup: relative paths in coordination docs; POSIX commands in Codex docs
  (`data/evidence/PUBLIC_DEMO.md`, `INTEGRATION_VALIDATION.md`, `docs/EVALUATION.md` — mechanical, content unchanged);
  Llama 3.2 license text withheld in `data/evidence/mv007-onellm-v1-records.json` (Codex file; one record, id
  recomputed, test passes); Relate skill LICENSE + NOTICE.md; THIRD_PARTY_NOTICES.md; docs/PUBLICATION_REVIEW.md.
- Records: D-032, D-033, M-034..M-036, B-011 updated, B-012 new, TASKS, STATE.

## Test results (actual)
| Command | Result |
|---|---|
| `cd backend && uv run pytest -q` (Windows) | 258 passed, 1 skipped; ruff clean |
| same, linux/x86_64 in the image | 259 passed |
| `scripts/check_deployment.py` vs container (512 MiB, hops 1, cert cap 5) | ALL PASS (health, isolation, both policies, rollback, export dedupe, verify, bounds, CORS, rate limit + spoof, 40-way concurrency, cap eviction) |
| retention check (cap 5, TTL 8 s) | count cap PASS, TTL sweep PASS |
| soak 60 s, 8 clients | 117–132 MiB, no 500 |
| full-history secret scan | no secrets; H-1..H-4 documented |

## Unverified
Hosted deployment (B-012); Render's X-Forwarded-For behaviour (M-036); Vercel build; frontend handling of 429.

## Instructions for the other agents
- **Antigravity:** `git merge main`. (1) B-006: adopt the KNOWN_PENDING fields in `frontend/src/contracts/models.ts`
  (now also `ErrorCode` `rate_limited`) and remove them from KNOWN_PENDING in `backend/tests/api/test_frontend_contract.py`
  (propose in a handoff; coordinator merges). Show `retryable` errors (429 `rate_limited` with `Retry-After`, 503
  `store_busy`) as "busy, retry" rather than failures; never fabricate a verdict. (2) B-010/M-033: E2E must create its
  store, support a POSIX venv path, not rewrite committed screenshots, and add a real-store run
  (`MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml`, Doey BLOCK → SmolLM2-135M PASS under
  `policy:publisher-documented-origin@1`). (3) MV-027: confirm `npm ci && npm run build` works with Vercel settings
  (root `frontend`, output `dist`, `VITE_API_BASE_URL`) and that the WASM worker loads from a static host.
- **Codex:** `git merge main`. Review the mechanical edits to your three docs and the withheld record in
  `mv007-onellm-v1-records.json`; if you regenerate evidence, apply `+text-withheld` to license files (D-033).
- **Owner:** B-012 steps in docs/DEPLOYMENT.md (Vercel first, then Render, then `VITE_API_BASE_URL`); B-011 history
  decision; B-009.

## Addendum (same session) — Codex release blocker and agent integration
- `6d591a4` + `d90ac31`: exact-id `PolicyRegistry` for REST and MCP (D-034); sentinel-file tests
  (`tests/api/test_policy_selection.py`); live probes against the image all `422 policy_invalid`.
- `35314ff`: public CORS accepts exact loopback http origins (needed by the real-store E2E), rejects lookalikes.
- Merged Codex `c4628d4` (`6ec8b76`) and Antigravity `4d81b03` (`1990ec2`); `d4e3485` post-merge fixes
  (KNOWN_PENDING → only `rate_limited`; portable commands; relative path). B-006 and B-010 closed.
- Verified on merged main: backend 265 passed / 1 skipped (Windows), 266 passed (Linux image); frontend lint,
  7 tests, build, test:browser, test:e2e (real store, public mode) PASS; final image `check_deployment.py` ALL PASS
  at 512 MiB (116 MiB).
- Antigravity follow-ups: adopt `rate_limited` (429 with Retry-After) and present 429/503 as "busy, retry"; the
  frontend test scripts leave Vite servers running on Windows (taskkill is spawned, not awaited) — make cleanup
  synchronous.
