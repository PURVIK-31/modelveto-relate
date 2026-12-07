# Handoff — <AGENT> — <TASK-ID>

<!-- Save as collaboration/handoffs/YYYY-MM-DD_HHMM_AGENT_TASK-ID.md (IST, 24h). One file per handoff.
     Concise and factual. No chat transcripts. Never claim a command/test succeeded unless it did. -->

- **Agent:** Claude Code | Codex | Antigravity
- **Task ID(s):** MV-0xx
- **Branch:** agent/…
- **Worktree:** ../worktrees/…
- **Starting commit:** <sha>
- **Ending commit:** <sha> (or "uncommitted" + reason)
- **Date/time (IST):** YYYY-MM-DD HH:MM

## Objective
<What this session set out to do.>

## Actual changes
- <What was really done.>

## Files created / modified
- `path` — <purpose>

## Important decisions
- <Decision + why. Architecture-level → propose an ADR below.>

## Commands executed
```
<exact commands that matter>
```

## Test results
| Command | Result (actual) |
|---|---|
| `uv run pytest -q` | e.g. `12 passed in 1.4s` / failures with names |

## Unverified assumptions
- <Anything relied on but not tested.>

## Known limitations
- …

## Blockers
- <None | description, repro, impact, proposed owner>

## Interface changes
- <None | contract/API/schema changes proposed or made, with file refs>

## Proposed updates for the coordinator
- TASKS: `MV-0xx → REVIEW` …
- MEMORY: <new verified finding, with evidence>
- DECISIONS: <proposed ADR>
- BLOCKERS: <open/close>

## Next recommended action
- …

## Instructions for the next agent
- …
