# Task Board (canonical — edited only by the integration coordinator on `main`)

Status ∈ TODO · IN_PROGRESS · BLOCKED · REVIEW · DONE. Agents propose changes in handoffs.
**2026-12-06 integration (main `6024904`):** Claude, Codex and Antigravity branches merged with owner approval.
DONE for MV-003/008–012/015 means verified on labeled synthetic fixtures; real-data verification is MV-007/MV-032.
MV-013 awaits Codex adversarial tests; MV-021 awaits human validation of the findings.
**2026-12-06 real-data slice (main `d24a920`):** MV-007, MV-014, MV-019 DONE (real store + synthetic tests);
MV-032 gate evidence recorded in docs/FEASIBILITY.md (owner decision pending). MV-017 is now unblocked (MV-019).
**2026-12-06 MVP milestone (main `d3a94ff`):** owner approved the gate (D-027, subject to B-009). B-004 resolved by
`policy:publisher-documented-origin@1` (D-028); real replacement Doey → SmolLM2-135M-Instruct-GGUF BLOCK → PASS,
certified and natively replayed; canonical `data/modelveto.rl` committed (D-029); MV-024 scanner and MCP firewall
workflow done; API/MCP concurrency via working copies (D-030).
**2026-12-06 GitHub checkpoint (main `a5b42fe`, tag `v0.1.0-mvp`):** private remote `PURVIK-31/modelveto` with all four
branches; MV-027 deployment config (Dockerfile + render.yaml, API image verified on linux/x86_64) — not deployed.
**2026-12-06 deployment security (main `046f640`):** public API limits (D-032), current-file publication cleanup
(D-033, B-011 history pending); hardened image verified at 512 MiB. MV-027 waits for owner account authorization (B-012).
**2026-12-06 integration (main `d4e3485`):** Codex `c4628d4` (MV-020 frozen evaluation → REVIEW; release blocker fixed by
D-034) and Antigravity `4d81b03` (B-006 and B-010 closed, `frontend/vercel.json`) merged; full suites pass on main.
Branches: C = `agent/claude-backend`, X = `agent/codex-data`, A = `agent/antigravity-ui`.
Backend test command (once `backend/` exists): `cd backend && uv run pytest -q`.
Target dates are IST guidance; re-plan after the MV-032 gate.

## Summary
| ID | Title | P | Owner | Status | Depends on | Target |
|---|---|---|---|---|---|---|
| MV-001 | Repository & collaboration setup | P0 | Claude | DONE | — | Dec 6 |
| MV-002 | Relate install & capability smoke test | P0 | Claude | DONE | MV-001 | Dec 6 |
| MV-003 | Graph schema load + Relate adapter | P0 | Claude | DONE | MV-002 | Dec 7 |
| MV-004 | Hugging Face crawler (bounded, cached) | P0 | Codex | DONE | MV-001 | Dec 7 |
| MV-005 | Pinned-revision evidence capture | P0 | Codex | DONE | MV-004 | Dec 7 |
| MV-006 | GGUF header bridge (Node) | P0 | Codex | DONE | MV-001 | Dec 7 |
| MV-007 | Evidence reconciliation (claims/conflicts/gaps → graph) | P0 | Claude | DONE | MV-003, MV-005 | Dec 7–8 |
| MV-008 | Ancestry traversal queries | P0 | Claude | DONE | MV-003 | Dec 7 |
| MV-009 | Deterministic policy engine | P0 | Claude | DONE | MV-008 | Dec 7–8 |
| MV-010 | Project dependency manifest | P0 | Claude | DONE | MV-003 | Dec 8 |
| MV-011 | Transactional replacement simulation | P0 | Claude | DONE | MV-009, MV-010 | Dec 8 |
| MV-012 | Certificate export | P0 | Claude | DONE | MV-009 | Dec 8 |
| MV-013 | Independent certificate verifier | P0 | Claude (+Codex adversarial tests) | DONE | MV-012 | Dec 8–9 |
| MV-014 | ModelVeto MCP server | P0 | Claude | DONE | MV-009, MV-011, MV-013 | Dec 9 |
| MV-015 | CLI policy gate | P0 | Claude | DONE | MV-009 | Dec 8–9 |
| MV-016 | Frontend scaffold + design system | P0 | Antigravity | DONE | MV-001 | Dec 7 |
| MV-017 | Frontend workflow screens (audit/explain/replace/verify) | P0 | Antigravity | REVIEW | MV-016, MV-019 | Dec 9–10 |
| MV-018 | Lineage graph visualization (Cytoscape) | P0 | Antigravity | REVIEW | MV-016 | Dec 8–9 |
| MV-019 | FastAPI service | P0 | Claude | DONE | MV-009 | Dec 8–9 |
| MV-020 | Evaluation harness & baselines | P0 | Codex | REVIEW | MV-009 | Dec 9–10 |
| MV-021 | Real-case corpus & manual validation | P0 | Codex + human | REVIEW | MV-005, MV-006 | Dec 7–8 |
| MV-022 | Documentation & README | P0 | Claude (all contribute) | IN_PROGRESS | — (continuous) | Dec 10–11 |
| MV-023 | Submission package | P0 | Human + Claude | TODO | all P0 | Dec 11 |
| MV-032 | Feasibility sprint gate review | P0 | Claude | DONE | MV-003…MV-009, MV-021 | Dec 7 eve |
| MV-033 | Publisher-origin foundation policy (B-004) | P0 | Claude | DONE | MV-009, MV-021 | Dec 6 |
| MV-034 | Canonical real store + evidence snapshot | P0 | Claude | DONE | MV-007, MV-032 | Dec 6 |
| MV-024 | Narrow Python dependency scanner | P1 | Claude (owner priority; Codex review) | DONE | MV-010 | — |
| MV-025 | Application blast radius (reverse impact) | P1 | Claude | TODO | MV-008 | — |
| MV-026 | Expanded model catalog | P1 | Claude (canonical store) + Codex (catalog) | IN_PROGRESS | MV-032 | — |
| MV-027 | Hosted demonstration | P1 | Antigravity (Vercel) · Claude (API image) · Owner (accounts, B-012) | BLOCKED | MV-017 | — |
| MV-031 | Canonical Graphify snapshot workflow | P1 (dev infra) | Claude | TODO | MV-003 | — |
| MV-028 | Browser WASM workbench | P2 | Antigravity | DONE | all P0 | — |
| MV-029 | GitHub Actions CI | P2 | Codex | TODO | MV-019 | — |
| MV-030 | SafeTensors header inspection | P2 | Codex | TODO | MV-006 | — |

## Details

### MV-001 — Repository & collaboration setup · P0 · Claude · REVIEW
Files: root docs, `docs/`, `collaboration/`, skeleton dirs, `backend/pyproject.toml`, `backend/app/contracts/`.
Acceptance: Git repo on `main` with initial commit; AGENTS.md/CLAUDE.md/SPEC.md and all specs present with real
content; task board, decisions, memory, handoff template; three agent branches + worktrees verified by
`git worktree list`; first Claude handoff; STATE.md matches verified state.
Tests: `cd backend && uv run pytest -q`; `python scripts/check_env.py`. Branch: `main`. Awaiting human review.

### MV-002 — Relate install & capability smoke · P0 · Claude · REVIEW
Acceptance: Relate CLI + `relate-db` pinned at 1.5.0; regression test covers persist/reopen, multi-hop and
multi-parent traversal, QPP, uniqueness constraint, cycle detection, transaction rollback with logical comparison.
Tests: `uv run pytest -q tests/test_relate_capabilities.py`. Branch: `main`.

### MV-003 — Graph schema load + Relate adapter · P0 · Claude · TODO
Files: `backend/app/graph/`. Acceptance: constraints for every label (GRAPH_SCHEMA I1); typed writer API (upsert repo/
revision/artifact, append-only evidence, claims, gaps, materialize DERIVED_FROM from claims); single-thread connection
owner; invariant checker for I1–I10 with tests on `tmp_path` stores; all Cypher parameterized.
Tests: `uv run pytest -q tests/graph`.

### MV-004 — Hugging Face crawler · P0 · Codex · TODO
Files: `backend/app/ingestion/hub_client.py`, `crawl.py`, `data/fixtures/seeds/*.yaml`. Acceptance: seed-list driven;
`GET /api/models/{repo}` capture of `sha`, tags, `cardData`, siblings, gated/private flags; recursive parent resolution
from `base_model` (scalar/list) with dedupe, depth limit, cycle detection, bounded concurrency, timeouts, retries with
backoff on 429/5xx, size caps; disk cache keyed by URL+sha; offline mode reads cache only; records selection criteria,
fetch time, counts, missingness. Never downloads weights; never bypasses gating. Network tests marked `network`.
Tests: unit tests with recorded fixtures (labeled) + one `-m network` smoke.

### MV-005 — Pinned-revision evidence capture · P0 · Codex · TODO
Files: `backend/app/ingestion/evidence_capture.py`, `data/evidence/`. Acceptance: README/model card YAML (safe loader),
`config.json`, `adapter_config.json`, LICENSE files fetched at `/resolve/<sha>/`; each produces an evidence record
matching `contracts.models.EvidenceRecord` (url, revision_sha, field, raw_value ≤ 4 KiB + truncated flag, content
sha256, parser + version, status, retrieved_at); missing files → `status: missing` records (not silence).
Tests: fixture-based parsing tests incl. malformed YAML, oversize fields, list vs scalar `base_model`.

### MV-006 — GGUF header bridge · P0 · Codex · TODO
Files: `tools/gguf-reader/`, `backend/app/ingestion/gguf_bridge.py`. Acceptance: contract in API_CONTRACT §5; pinned
`@huggingface/gguf@0.4.6`; fetch wrapper requiring 206 + Content-Range, streaming byte cap, per-request timeout,
HF-only redirects; emits selected `general.*` keys and base_model entries only; Python wrapper runs it without a shell,
validates JSON, maps to evidence records. Tests: local HTTP server tests for non-206 response, cap exceeded, redirect
off-host, malformed header; one `network` test on the Qwen sample in MEMORY M-006.

### MV-007 — Evidence reconciliation · P0 · Claude · TODO
Files: `backend/app/evidence/`. Acceptance: evidence → LicenseClaims/AncestryClaims/Gaps per GRAPH_SCHEMA; license
normalization table (policy-referenced, versioned); CONFLICTS_WITH for disagreeing claims; undeclared roots get gaps;
idempotent re-ingestion. Tests: contradiction, missing keys, multi-parent, repo-only parent basis.

### MV-008 — Ancestry traversal · P0 · Claude · TODO
Files: `backend/app/graph/queries.py`. Acceptance: query templates with IDs (Q_ANCESTRY_V1, Q_IMPACT_V1,
Q_CYCLES_V1, Q_CLOSURE_CLAIMS_V1); bounded depth/nodes with frontier reporting; verified on Relate 1.5.0; timings
recorded on a ≥300-revision store. Tests: multi-hop, multi-parent, cycle, truncation.

### MV-009 — Deterministic policy engine · P0 · Claude · TODO
Files: `backend/app/policy/`, `data/policies/strict-permissive.yaml`. Acceptance: POLICY_SPEC §4 semantics; pure
evaluator over an evaluation input; deterministic sorted output; all POLICY_SPEC §7 cases with pre-written expectations.

### MV-010 — Project dependency manifest · P0 · Claude · TODO
Files: `backend/app/policy/manifest.py` (or `graph/manifest.py`). Acceptance: API_CONTRACT §6 schema, safe YAML,
validation errors, loads Application/Slots into graph; synthetic flag required.

### MV-011 — Transactional replacement · P0 · Claude · TODO
Files: `backend/app/simulation/`. Acceptance: candidate filter + deterministic ranking; native tx swap of `USES`;
re-evaluate all affected checks; rollback in `finally`; logical before/during/after comparison; no persistent writes;
result matches `SimulationResult`. Tests: rollback on exception, no-candidate case, store unchanged.

### MV-012 — Certificate export · P0 · Claude · TODO
Files: `backend/app/certificates/export.py`. Acceptance: CERTIFICATE_SPEC §2–4; canonical hashing; includes full
policy-relevant closure; deterministic bundle bytes for same input.

### MV-013 — Independent certificate verifier · P0 · Claude (+Codex tests) · TODO
Files: `backend/app/certificates/verify.py`, `tests/integration/test_certificate_tamper.py` (Codex). Acceptance:
CERTIFICATE_SPEC §5 algorithm; all §6 adversarial tests pass; runs with network disabled.

### MV-014 — ModelVeto MCP server · P0 · Claude · TODO
Files: `backend/app/mcp/`. Acceptance: verify `mcp` SDK API first (record in MEMORY); five tools per API_CONTRACT §4
calling the service layer; typed schemas; structured errors; stdio smoke test from a real MCP client; config snippets
for Claude Code / Codex / Antigravity in README.

### MV-015 — CLI policy gate · P0 · Claude · TODO
Files: `backend/app/cli/`. Acceptance: commands + exit codes per API_CONTRACT §3; `--json` single document; tests assert
nonzero exit on BLOCK/UNKNOWN/unverified.

### MV-016 — Frontend scaffold + design system · P0 · Antigravity · TODO
Files: `frontend/`. Acceptance: Vite + React + TS + Tailwind (+ shadcn/ui where useful) + Cytoscape pinned; design tokens
for PASS/BLOCK/UNKNOWN (accessible, not color-only); layout shell for the single focused workspace; API client generated
or typed against API_CONTRACT; any fixture data visibly labeled "SYNTHETIC FIXTURE"; lint + unit test + build pass.
No production fake verdicts.

### MV-017 — Workflow screens · P0 · Antigravity · TODO
Acceptance: model/project picker, policy select, verdict with reasons and evidence links, candidate comparison,
before/after requirements, simulation result incl. rollback check, certificate verify view; wired to real API;
browser tests (Playwright or equivalent) for the demo path.

### MV-018 — Lineage graph visualization · P0 · Antigravity · TODO
Acceptance: Cytoscape rendering of `LineageGraph` with relation types, multi-parent layout, gap nodes, conflict edges,
highlighted violating path; evidence inspector panel on click; performance OK at ~200 nodes.

### MV-019 — FastAPI service · P0 · Claude · TODO
Files: `backend/app/api/`. Acceptance: endpoints per API_CONTRACT §2; single graph worker thread; error envelope;
OpenAPI published for the frontend; tests with TestClient on tmp stores.

### MV-020 — Evaluation harness · P0 · Codex · TODO
Files: `tests/evaluation/`. Acceptance: EVALUATION.md methodology; labeled cases with reviewer/date; baselines
(card-only; amagi-weights where comparable, CLI verified first); metrics computed by script; results + commands in
EVALUATION.md.

### MV-021 — Real-case corpus & manual validation · P0 · Codex + human · TODO
Acceptance: ≥ 10 flagged real cases manually reviewed (URLs + SHAs); each labeled real/synthetic; findings recorded
honestly incl. "no contradiction found" outcomes; candidate demo case proposed to coordinator.

### MV-022 — Documentation & README · P0 · Claude · TODO
Acceptance: README final per SPEC §8; exact tested commands; `relate info` output; limitations; AI_USAGE complete.

### MV-023 — Submission package · P0 · Human + Claude · TODO
Acceptance: DEMO_PLAN checklist complete; clean-clone run recorded; name check; license confirmed; publish approved by human.

### MV-032 — Feasibility gate · P0 · Claude · TODO
Acceptance: FEASIBILITY.md table updated with evidence; gate decision recorded in DECISIONS.md; owner informed.

### P1/P2 (MV-024…MV-031)
Detailed acceptance criteria written when promoted. MV-031: coordinator generates `graphify update .` snapshots from
`main` after integrated architecture changes and records the source commit in `graphify-out/SNAPSHOT.md`.
