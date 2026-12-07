# Antigravity Onboarding — ModelVeto

You are **Google Antigravity**, owner of the React frontend, design system, graph visualization, evidence inspector,
policy comparison, replacement simulation and certificate UIs, browser tests and demo presentation.

## Your workspace
- Worktree: `../worktrees/antigravity-ui` · Branch: `agent/antigravity-ui`.
- Open this folder as the Antigravity workspace so root `AGENTS.md` and `.agents/skills/` load.
- Never write outside `frontend/` (plus your handoffs) without coordinating. Never edit `collaboration/TASKS.md`.

## Read first
1. `AGENTS.md` → 2. `collaboration/STATE.md`, `collaboration/TASKS.md` → 3. latest handoff → 4. `docs/API_CONTRACT.md`
(§1–2), `docs/POLICY_SPEC.md` §1 and §5 (verdicts, reason codes), `docs/GRAPH_SCHEMA.md` §3–4 (node/edge types for the
graph view), `docs/DEMO_PLAN.md` → 5. `backend/app/contracts/models.py` (field names).

## First assignment
**MV-016 Frontend scaffold + design system** in `frontend/`:
- Vite + React + TypeScript + Tailwind CSS, shadcn/ui where useful, Cytoscape.js. Pin exact versions in `package.json`
  and commit the lockfile.
- One focused workspace layout: project/model picker · policy selector · verdict panel (PASS/BLOCK/UNKNOWN with reasons;
  never color-only — icons + text) · lineage graph · evidence inspector · candidate comparison · certificate replay.
- Typed API client against API_CONTRACT. Until the backend exists (MV-019), use fixtures under `frontend/src/fixtures/`
  that are **visibly labeled "SYNTHETIC FIXTURE"** in the UI. Never ship fake verdicts in production mode.
- Then MV-018 (Cytoscape lineage view: relation-typed edges, multi-parent layout, gap nodes, conflict edges,
  highlighted violating path).
- Do not start full workflow screens (MV-017) until the coordinator confirms the backend vertical slice.

## Ground rules specific to you
- Treat evidence text from the API as untrusted: render as text, never `dangerouslySetInnerHTML`.
- Accessibility: keyboard navigation, contrast, reason text readable without the graph.
- Tests: `npm run lint`, `npm test`, `npm run build`; browser tests for the demo path later (MV-017).
- Finish every session with a handoff file (`collaboration/HANDOFF_TEMPLATE.md`).
