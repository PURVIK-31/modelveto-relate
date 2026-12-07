# AI and Third-Party Tool Usage Disclosure

Maintained throughout the hackathon for the Devpost disclosure. Update when a new tool is used significantly.

## AI assistants used in development
| Tool | Role | Notes |
|---|---|---|
| Claude Code (Anthropic) | Lead architecture, backend, specs, integration coordination | Contracts, graph schema, policy engine, simulation, certificates/verifier, API, MCP, CLI, scanner, canonical store, deployment config, `main` merges (branch `agent/claude-backend`) |
| OpenAI Codex | Ingestion, GGUF bridge, evidence acquisition, evaluation, adversarial tests | HF ingestion, `tools/gguf-reader`, public evidence pack, evaluation prelabels and pilot (branch `agent/codex-data`) |
| Google Antigravity | Frontend, UI/UX, browser testing | React/Vite UI, Relate WASM workbench, Playwright E2E, screenshots (branch `agent/antigravity-ui`) |
| ChatGPT (OpenAI) | Earlier planning research and the planning brief | Brief is research context; superseded items recorded in DECISIONS.md |

Every agent's work is recorded in `collaboration/handoffs/` and attributed by branch. AI-generated code is integrated
by the coordinator only after tests with independently written expectations pass; the human owner holds final
authority, and the owner's manual validation of the real-world findings is tracked as B-009.

## AI at runtime
None. Verdicts, replacements and certificate verification are deterministic and require no LLM or paid API.

## Development-time tools
- Graphify (`graphifyy`, Graphify-Labs) — local code knowledge graph for agent navigation; code-only AST mode, no
  repository content sent to LLM services unless a human explicitly runs semantic extraction.
- Relate agent skill bundle (Relate 1.5.0, Apache-2.0, Neo4j, Inc.) vendored under `.claude/skills/relate` and
  `.agents/skills/relate` with its license and attribution (`LICENSE`, `NOTICE.md`).

## Third-party runtime libraries (exact pins; full inventory in THIRD_PARTY_NOTICES.md)
- Backend (`backend/uv.lock`): `relate-db` 1.5.0 (Apache-2.0), FastAPI 0.165.2 (MIT), Pydantic 2.14.4 (MIT),
  Uvicorn 0.55.0 (BSD-3-Clause), httpx 0.29.0 (BSD-3-Clause), PyYAML 6.0.4 (MIT), `mcp` 2.3.0 (MIT).
- GGUF bridge (`tools/gguf-reader/package-lock.json`): `@huggingface/gguf` 0.4.6 (MIT).
- Frontend (`frontend/package-lock.json`): `@relate/relate-wasm` 1.5.0 (Apache-2.0), React / React DOM 19.3.1 (MIT),
  Cytoscape.js 3.35.0 (MIT), `lucide-react` 1.88.0 (ISC); build tooling Vite, Tailwind CSS, TypeScript (dev only).

## Data
Public Hugging Face Hub metadata and the versioned arXiv paper 2502.02737v1, pinned to revisions and content hashes.
The canonical evidence snapshot keeps URLs, hashes and short excerpts; full license-file texts are withheld
(`+text-withheld`), including in the earlier MV-007 record file (withheld 2026-12-06; the text remains in Git history,
see docs/PUBLICATION_REVIEW.md). Third-party model cards and papers remain under their authors' terms.
