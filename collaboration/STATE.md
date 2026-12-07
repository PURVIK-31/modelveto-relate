# Project State (verified snapshot)

**Last updated:** 2026-12-06 · by Claude Code (integration coordinator)
**Phase:** MVP real-world workflow complete: AUDIT → EXPLAIN → REPLACE → VERIFY on real evidence. Gate approved by the
owner (D-027) subject to manual validation of the pinned evidence (B-009).
**Integrated `main`:** merges `a79b85b` (Codex), `59507fe` (Antigravity), `d3a94ff` (milestone), `0f7d5d6` (fix);
`24488a3` deployment config, `b8e29b1` Linux verify-path fix, `4e0fd1f` checkpoint (tag `v0.1.0-mvp`); `78116ed`
public API limits, `046f640` publication cleanup, `6d591a4` exact-id policy selection (D-034), `35314ff` CORS loopback;
merges `6ec8b76` (Codex MV-020) and `1990ec2` (Antigravity B-006/B-010/Vercel), `d4e3485` integration; records here.
**Remote backup:** https://github.com/PURVIK-31/modelveto — **PRIVATE**; branches `main`, `agent/claude-backend`,
`agent/codex-data`, `agent/antigravity-ui` pushed (no force) and SHA-verified against local. Do not make public
before B-011 (history items in docs/PUBLICATION_REVIEW.md).
**Deadline:** internal 2026-12-11 evening IST · hard 2026-12-12 07:30 IST

## Integrated release 2026-12-06 (model coverage, MV-026) — current
- `main` `3be88cd` = merge (--no-ff) of `agent/claude-model-coverage` `16b7563` on top of PR #1/#2 (copper landing +
  workspace); pushed and SHA-verified on the PRIVATE remote; tag `v0.1.0-mvp` untouched.
- Final evidence review (MODEL_COVERAGE_REPORT.md §0): of 23 new declarations, 16 accepted, 5 reclassified
  `training_mentioned` (Qwen2.5 ×4, Mistral-7B-v0.1), 2 withdrawn (Phi-3-mini-4k / Phi-3.5-mini instruct). Store
  rebuilt offline: logical `f3f5580d…`, 253 revisions, 6,027 evidence. Verdicts: strict 0 PASS / 66 BLOCK / 187 UNKNOWN;
  publisher 41 / 66 / 146 (18 accepted roots, 9 families). Owner validation still pending (B-009).
- Tests on merged main: backend 310 passed / 1 skipped, ruff clean; Node 17/17; frontend lint clean, 30 tests, build OK,
  browser WASM PASS, real-store public-mode E2E PASS; 8/8 committed certificates VERIFIED + REPRODUCED.
- Hosted: Render `modelveto-api` deploy `dep-dcapn8tg1s2s73bvndeg` live on `3be88cd`; `check_deployment.py --hosted` ALL PASS
  (store counts match `data/modelveto.manifest.json`). Vercel production built `3be88cd` from GitHub and calls the hosted API.
  **Open (owner): the Render service env var `MODELVETO_MANIFESTS` still lists only `demo-local-assistant.yaml`**, so 5 of 6
  scenarios return 404 on the hosted API; set it to the value in `render.yaml` and redeploy.
- **Freeze (owner instruction, 2026-12-06):** core architecture, frontend design and model coverage are frozen. Only
  demonstrated defects, security issues, evidence inaccuracies or deployment blockers get fixed. Remaining priorities:
  independent evaluation, documentation, reproducibility, final presentation.

## Working (verified by execution on integrated main)
- Backend `cd backend && uv run pytest -q` → **265 passed, 1 skipped** (Windows; **266 passed** on linux/x86_64 in the
  deployment image) (symlink test; Windows permission), 2 network
  tests deselected; `ruff check .` clean. Real-data regressions now run from committed data (no cache).
- Node `cd tools/gguf-reader && node --test` → 17 passed. Frontend `npm run lint` clean, `npm test` 7 passed,
  `npm run build` OK, `npm run test:browser` PASS, `npm run test:e2e` PASS (live FastAPI in public mode + Vite + Edge;
  canonical real store: Doey BLOCK, SmolLM2-135M UNKNOWN strict / PASS publisher policy, rollback, VERIFIED).
- **Canonical real store** `data/modelveto.rl`: 196 revisions, 4,534 evidence, 348 license / 364 ancestry / 4 foundation
  claims, 216 DERIVED_FROM, 141 gaps, invariants clean; rebuilt offline from
  `data/evidence/canonical/modelveto-evidence-2026-12-06.json`; logical snapshot `1e06fbb3…`
  (`data/modelveto.manifest.json`). Real evidence only.
- Real verdicts (production engine, not hardcoded):
  | Model (pinned) | strict-permissive@1 | publisher-documented-origin@1 |
  |---|---|---|
  | DoeyLLM/OneLLM-Doey-V1-…-Q8_0-GGUF@a943905f | BLOCK (`llama3.2` at meta-llama/Llama-3.2-1B-Instruct, 2 routes) | BLOCK |
  | bartowski/SmolLM2-135M-Instruct-GGUF@09816acd | UNKNOWN (UNDECLARED_ROOT, no org attestation) | **PASS** (root SmolLM2-135M@93efa2f accepted from bound publisher documentation) |
  | HuggingFaceTB/SmolLM2-360M-Instruct-GGUF@593b5a2e | UNKNOWN (root) | PASS as a model; UNKNOWN in the demo slot (no Hub task on the GGUF revision) |
  | Qwen/Qwen2.5-0.5B-Instruct-GGUF@9217f5db | UNKNOWN (UNDECLARED_ROOT at Qwen2.5-0.5B, now resolved) | UNKNOWN |
- Real replacement (demo slot, illustrative wiring, requires task + llama architecture + ≤2B params + GGUF): Doey →
  SmolLM2-135M-Instruct-GGUF **BLOCK → PASS** under the publisher policy (BLOCK → UNKNOWN under strict) in a native
  transaction, before == after ≠ during. Certificates `data/certificates/real/`: VERIFIED offline and with live
  refetch (60/60, 122/122 sources), REPRODUCED by native replay.
- MCP firewall workflow over a real stdio session on the canonical store (`python -m app.mcp.demo`):
  audit_repository BLOCK → audit_project BLOCK → find_replacements (#1 PASS 135M) → simulate BLOCK → PASS →
  export_certificate → verify_certificate VERIFIED. REST workflow on the real store verified in-process.
- Fresh clone of `main` reproduces: backend suite, MCP demo, canonical store logical snapshot (committed and offline
  rebuild), both real certificates VERIFIED + REPLAYED, Node 17/17, frontend lint/test/build/browser/E2E (E2E needs
  `.tmp/demo.rl`, M-033).
- Hosted preview (MV-027): hardened API image (D-032: rate limits that ignore client-written forwarding entries,
  in-flight gate + deadlines, bounded/deduplicated/expiring certificates, explicit CORS, scrubbed errors) verified at
  512 MiB with `scripts/check_deployment.py`: all checks pass; idle 68 MiB, soak 117–132 MiB.
- **Hosted backend live** (2026-12-06): https://modelveto-api.onrender.com (Render free, service `modelveto-api`,
  deployed `da35caf`, auto-deploy off; created with the Render CLI under the owner's login). Hosted
  `check_deployment.py --hosted` ALL PASS: real store, both policies, rollback, export/verify, bounds, CORS for
  https://modelveto.vercel.app only, per-client rate limit not bypassable via spoofed X-Forwarded-For (hops=3,
  M-036), 40-way burst handled. Frontend https://modelveto.vercel.app is live but not yet pointed at the API (B-012).
- Publication cleanup of current files done (D-033): no secrets in any revision; THIRD_PARTY_NOTICES.md; Relate skill
  LICENSE/NOTICE; license texts withheld. Historical items H-1..H-4 await the owner (B-011).
- MV-024 scanner: `scan` / `audit-repo` (exit 0/10/11) / MCP `audit_repository`; `examples/local-assistant` → BLOCK.

## Not implemented / unverified
- Owner manual validation of findings and publisher declarations (B-009). Independent agent trials and baseline
  benchmark (MV-020). Hosted deployment
  (MV-027) not deployed. Expansion catalog (565 pins) not in the canonical store (MV-026). Unsigned certificates cannot
  prove source authenticity or completeness (CERTIFICATE_SPEC §1.1).

## Blockers (BLOCKERS.md)
B-009 manual validation (owner) ·
B-011 history decision (owner) · B-012 hosting account authorization (owner) · B-008 catalog frontier (mitigated) · B-001 (mitigated). Closed/resolved: B-004 (D-028), B-005, B-006, B-007, B-010.

## Active task owners
| Task | Owner | Status |
|---|---|---|
| B-009 manual validation, MV-023 submission, B-011 history decision, B-012 Vercel + Render connection | Owner | next |
| MV-020 review follow-ups, MV-024 adversarial cases, MV-026 catalog; review D-032/D-034 | Codex | next |
| `rate_limited` adoption + 429/503 "busy, retry" UX; orphaned Vite servers after test scripts on Windows; Vercel build check | Antigravity | next |
| Hosted real-data checks + deployment tag once B-012 is done; MV-022 docs/demo script | Claude | next |

## Workspaces
| Path | Branch |
|---|---|
| `<repo>` | `main` (coordinator) |
| `../worktrees/claude-backend` | `agent/claude-backend` (synced to main) |
| `../worktrees/codex-data` | `agent/codex-data` (must `git merge main`) |
| `../worktrees/antigravity-ui` | `agent/antigravity-ui` (must `git merge main`) |

## Setup and test commands (verified)
```
cd backend && uv sync && uv run pytest -q && uv run ruff check .
npm --prefix tools/gguf-reader ci && (cd tools/gguf-reader && node --test)
cd frontend && npm ci && npm run lint && npm test && npm run build && npm run test:browser && npm run test:e2e
cd backend && uv run python -m app.mcp.demo            # real MCP workflow on data/modelveto.rl
# canonical rebuild, real CLI workflow, REST/MCP configuration: backend/README.md
```
