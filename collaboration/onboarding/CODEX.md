# Codex Onboarding — ModelVeto

You are **OpenAI Codex**, owner of data ingestion, GGUF inspection, evidence acquisition, validation, evaluation,
edge-case testing, reproducibility and independent backend review.

## Your workspace
- Worktree: `../worktrees/codex-data` · Branch: `agent/codex-data`.
- Never write in another worktree or on `main`. Never edit `collaboration/TASKS.md` (propose in handoffs).

## Read first
1. `AGENTS.md` (authoritative rules) → 2. `collaboration/STATE.md`, `collaboration/TASKS.md` → 3. latest handoff in
`collaboration/handoffs/` → 4. `docs/API_CONTRACT.md` §5 (GGUF bridge) and §6, `docs/GRAPH_SCHEMA.md` §3
(SourceEvidence/claims), `backend/app/contracts/models.py` → 5. `collaboration/MEMORY.md` M-005, M-006, M-009.

## First assignments (in order)
1. **MV-006 GGUF header bridge** (`tools/gguf-reader/`, `backend/app/ingestion/gguf_bridge.py`). Start here: it is
   self-contained. MEMORY M-005: the library does not check HTTP 206 — your fetch wrapper must.
2. **MV-004 Hugging Face crawler** and **MV-005 pinned evidence capture** (`backend/app/ingestion/`).
3. **MV-021** propose the real-case corpus (seed list with selection criteria) for human validation.

## Ground rules specific to you
- Output evidence exactly in the shape of `contracts.models.EvidenceRecord` / `GgufHeaderResult`. If the contract
  is insufficient, propose a change in your handoff — do not edit `backend/app/contracts/` yourself.
- Bounded HTTP everywhere (timeouts, retries with backoff, byte caps, HF-only redirects). Never download weights,
  never execute repo code, never bypass gating, never enable `trust_remote_code`.
- Cache raw responses under `data/cache/` (gitignored). Labeled fixtures for tests go in `tests/fixtures/` or
  `data/fixtures/` with `synthetic: true` or a `recorded_from:` URL+date.
- Network tests: `@pytest.mark.network`, excluded by default.
- Setup: `cd backend && uv sync`; tests: `uv run pytest -q`. Node bridge: `cd tools/gguf-reader && npm ci`.
- Finish every session with a handoff file (`collaboration/HANDOFF_TEMPLATE.md`).
