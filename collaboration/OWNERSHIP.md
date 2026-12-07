# Ownership, Branches and Workspaces

Integration coordinator: **Claude Code** (main checkout). Final authority: **human owner**.
Verified with `git worktree list` — see STATE.md for the latest verification timestamp.
Paths: `<repo>` is the main checkout; `../worktrees/<name>` are sibling directories next to it (any machine).

| Agent | Branch | Workspace (relative to `<repo>`) | Owns (write) |
|---|---|---|---|
| Integration coordinator (Claude Code) | `main` | `<repo>` | `collaboration/{STATE,TASKS,MEMORY,DECISIONS,BLOCKERS,OWNERSHIP,CHANGELOG}.md`, merges (with human approval), canonical `graphify-out/`, `data/modelveto.rl` |
| Claude Code (backend) | `agent/claude-backend` | `../worktrees/claude-backend` | `backend/app/{contracts,graph,evidence,policy,simulation,certificates,api,mcp,cli}`, `docs/{GRAPH_SCHEMA,POLICY_SPEC,CERTIFICATE_SPEC,API_CONTRACT,ARCHITECTURE}.md`, `data/policies/` |
| OpenAI Codex | `agent/codex-data` | `../worktrees/codex-data` | `backend/app/ingestion/`, `tools/gguf-reader/`, `data/{evidence,fixtures}/` (ingestion), `tests/{integration,evaluation,fixtures}/`, `docs/EVALUATION.md` results |
| Google Antigravity | `agent/antigravity-ui` | `../worktrees/antigravity-ui` | `frontend/`, `docs/DEMO_PLAN.md` (presentation sections), UI screenshots |

Shared (propose via handoff, coordinator applies): `AGENTS.md`, `SPEC.md`, `backend/app/contracts/`, all `docs/*SPEC*`
and `API_CONTRACT.md`, `backend/pyproject.toml` dependency changes, `.gitignore`, `.graphifyignore`.

Everyone writes: their own new files in `collaboration/handoffs/` and `collaboration/logs/`.

## Rules
- One agent with write access per working tree. Never edit files in another agent's worktree.
- Cross-owner change: write it in a handoff ("Proposed change to <path>: …"), wait for coordinator.
- Each worktree uses its own Relate scratch stores under `<worktree>/.tmp/`.
- Sync: `git merge main` inside your worktree before dependent work. Never force-push or reset others' branches.
