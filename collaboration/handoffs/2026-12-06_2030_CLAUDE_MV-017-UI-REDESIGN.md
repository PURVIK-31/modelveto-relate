# Handoff — Claude Code — MV-017 (UI redesign, owner-requested)

- **Agent:** Claude Code (second session, UI only; the backend was handled by a parallel session)
- **Task ID(s):** MV-017 (frontend workflow screens). The owner requested the redesign directly and approved committing to agent/claude-ui. Not merged.
- **Branch:** agent/claude-ui (new from main `4766e97`; main merged in afterwards)
- **Worktree:** ../worktrees/claude-ui (new; does not touch the Antigravity or backend worktrees)
- **Starting commit:** 4766e97
- **Ending commit:** see `git log agent/claude-ui` (redesign commit + merge of main)
- **Date/time (IST):** 2026-12-06 20:30 (redesign), commit checkpoint later the same evening

## Objective
The owner said the frontend "looks sloppy" and asked for a redesign using impeccable and unslop. Pinned direction: a simple white background, a little sky blue, a black starfield gradient, good fonts, minimal text, working UX, and more screen for whatever has priority. Commit checkpoint requirements: functional parity with the old UI, reliable tests, a cold-start/rate-limit experience, and licenses.

## Actual changes
- **Stage-driven layout.** AUDIT / EXPLAIN / REPLACE / VERIFY now switch the main view; the old stepper only highlighted. Each stage gives its priority content most of the screen. A stage checkmark appears only when this session visited the stage and it holds a result.
- **Visual system:** white surface; night band (black → navy → sky → white, with static seeded stars); sky as the one accent; toned BLOCK / UNKNOWN / PASS colors; self-hosted Geist / Geist Mono. Documented in DESIGN.md and `.impeccable/design.json`.
- **Truthful figures:**
  - The graph colors nodes from the API's `props.status`. The old UI read `props.verdict`, so verdict colors never showed.
  - The simulation figure shows the API's slot-level verdicts on both sides and animates only the verdict actually returned. No BLOCK → PASS is assumed.
  - The candidate table has one check column per requirement.
  - The rollback figure shows the before/during/after hashes.
  - The replay shows claimed vs recomputed, plus the count of each check.
- **Cold start (Render free tier):** live mode health-checks with bounded retries (about 56 s; honors Retry-After; stops at once on a non-retryable answer). It shows "Starting the backend" with an "Explore real evidence offline" button, and a Reconnect action once it gives up.
- **Rate limits:** `ModelVetoApiClient` now parses `Retry-After` (`retryAfterSeconds`). On a 429/503 an action shows a busy message and a `Retry in Ns` countdown. Audit, simulate, export and verify are never retried automatically.
- **Frontend contract:** `ErrorCode` gains `rate_limited`, matching what the backend already returns.
- **Mobile:** after an audit the target form folds to one line with an Edit button, so the verdict lands on the first screen. Requirement-check columns appear from 768px. No sideways scrolling.
- **Browser test harness** (`tests/browser/harness.mjs`):
  - free ports by default, overridable with `MODELVETO_BROWSER_TEST_PORT`, `MODELVETO_E2E_API_PORT` and `MODELVETO_E2E_WEB_PORT`
  - binds 127.0.0.1, and passes `--bypass-lock` to Vite for the isolated test servers
  - kills process trees synchronously (`taskkill /T /F` on Windows, process group on POSIX), also on exit and on signals
  - the old scripts ran async `taskkill` and then `process.exit`, which left Vite orphaned
- **Licenses:** Geist and Geist Mono (OFL-1.1) are in THIRD_PARTY_NOTICES.md, and their license texts ship in the build at `/licenses/` (`frontend/public/licenses/`). The unslop (CC BY 4.0) credit is in DESIGN.md and THIRD_PARTY_NOTICES.md.

## Files created / modified
- `frontend/src/components/*`: WorkflowWorkspace (render, stage routing, cooldown, simulation figure), NightSky (new), StatusBadge, LineageGraphCanvas, EvidenceInspector, EvidenceComparisonPanel, WasmWorkbenchPanel (styling only; WASM logic unchanged)
- `frontend/src/lib/{format.ts,useBackendConnection.ts}` (new); `frontend/src/api/client.ts` (Retry-After); `frontend/src/contracts/models.ts` (`rate_limited`)
- `frontend/src/index.css`, `frontend/index.html`, `frontend/package*.json` (`@fontsource-variable/geist{,-mono}` 5.3.0), `frontend/public/licenses/*`
- Tests: `src/components/__tests__/WorkflowWorkspace.test.tsx`, `src/api/__tests__/client.test.ts`, `tests/browser/{harness.mjs,wasm_and_ui.mjs,e2e_live_backend.mjs}`
- `frontend/README.md`, `frontend/screenshots/01..09` (captured by the live E2E), `THIRD_PARTY_NOTICES.md`
- `PRODUCT.md`, `DESIGN.md`, `.impeccable/design.json`, `.impeccable/surfaces/*` (design records)
- No backend, data, shared-docs or other agents' files changed.

## Changed test assertions (all deliberate)
- **Stage button names** "1. AUDIT".."4. VERIFY" → "Audit".."Verify". The test now also asserts `aria-current="step"`, which is stronger.
- **Flow:** tests now click the Replace or Verify stage before acting, because those panels are now views.
- **Rollback wording:** `restored: true` / `persisted_changes: false` → "Graph restored after rollback" / "Nothing persisted". Both render from the same API fields.
- **Labels:** CONFLICTS_WITH → "Conflict", "SYNTHETIC FIXTURE" → "Synthetic fixture", "REAL PINNED EVIDENCE" → "Real pinned evidence", "Real Evidence + WASM" → "Real evidence".
- **Removed:** nothing.
- **New unit checks:**
  - bounded retries; cold-start state
  - stop on non-retryable answers
  - Retry-After cooldown with no automatic retry
  - an UNKNOWN simulation is shown as UNKNOWN
  - Retry-After parsing
- **New E2E checks:**
  - verdict colors read from the browser
  - both ancestry routes (message and graph nodes)
  - SmolLM2 PASS under publisher-documented-origin
  - the rank-2 simulation matches its own row verdict
  - the hash-match figure
  - WASM result content
  - mobile verdict in the first viewport, and no sideways scroll

## Test results (actual, this checkpoint)
| Command | Result |
|---|---|
| `npm run lint` | clean |
| `npm test` | 3 files, 13 passed |
| `npm run build` | OK; `dist/licenses/*.txt` present |
| `npm run test:browser` (unmodified script) | PASS |
| `npm run test:e2e` (unmodified script; free ports; another session held 8000/5173) | PASS |
| leftover vite/uvicorn processes after the runs | none |

## Known limitations
- Hard-coded colors not yet tokenized: graph hexes, health dots, night track #070b16 (reported in the DESIGN.md refresh).
- Not checked against the hosted Vercel/Render deployment.

## Proposed coordinator actions
- After owner approval: merge `agent/claude-ui` into main with `--no-ff`, run the full frontend suite on main, and redeploy Vercel. No backend redeploy is needed.

## Addendum: logo, landing page, rate-limit UX (after merge c90fcaf)
- **Owner logo:** trimmed, unaltered crops are in `frontend/public/brand/`: full logo, mark, favicons, apple-touch icon, 1200×630 OG image.
  - The mark sits on a white tile in the night band, because its nodes and check are transparent.
  - The full logo appears on light surfaces only (README, OG image).
  - The wordmark is live text: "Model" in white, "Veto" in sky.
- **Landing page at `/`:** explains the tool, the four stages and the non-claims; "Start now" links to the workspace, which moved to `/app`. Routing has no new dependency, and Vercel's SPA rewrite covers `/app`.
- **Rate-limit UX:**
  - A 429 on the candidate lookup used to leave the Replace stage silently empty. It now says "Candidates did not load" and offers a manual "Load candidates" retry that respects Retry-After.
  - Evidence details that failed to load show a note.
  - The live E2E now raises only the per-client rate (`MODELVETO_RATE_PER_MIN=1200`, burst 200) with public mode otherwise intact. This removed an intermittent failure; 429 handling is unit-tested.
- **Tests:**
  - unit: 16 passed (new: landing routes, deep link, candidates 429 retry)
  - `test:browser`: PASS, now including landing captures and no sideways scroll at 390px
  - `test:e2e`: PASS on three consecutive runs
