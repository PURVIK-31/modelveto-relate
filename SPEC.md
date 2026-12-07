# ModelVeto — Locked Project Specification

Status: LOCKED (2026-12-06). Changes require human approval and a new entry in
[collaboration/DECISIONS.md](collaboration/DECISIONS.md).

## 1. Identity
- **Name:** ModelVeto (working title; name availability check before publishing is tracked in MV-023).
- **Tagline:** Trust the lineage, not the label.
- **Category:** AI supply chain · agent safety · graph intelligence.
- **Product:** Proof-carrying AI model dependency firewall.
- **Event:** Relate by Neo4j Hackathon 2026. Contest period Nov 11 – Dec 11, 2026 (PST).
  Deadline Dec 11, 6 PM PST = **Dec 12, 07:30 IST**. Internal target: Dec 11 evening IST.

## 2. Problem
AI coding agents and developers choose pretrained models by advertised license, task fit and size. Models
form dependency graphs (foundation → fine-tune → adapter → merge → quantization). Model cards, Hub tags,
artifact (GGUF) headers, license files and ancestry declarations can be incomplete or contradictory, so a
dependency whose own tag looks acceptable may conflict with an organization's declared deployment policy
through a transitive ancestor.

## 3. Solution
ModelVeto builds a persistent, evidence-backed knowledge graph in Relate. For a proposed dependency it:
1. **AUDIT** — reconciles multi-source evidence pinned to exact revisions, traverses multi-hop and
   multi-parent ancestry, and evaluates a declared policy deterministically: PASS / BLOCK / UNKNOWN.
2. **EXPLAIN** — cites the exact rule, evidence records, gaps and graph path behind the verdict.
3. **REPLACE** — finds candidates satisfying the slot's declared requirements and simulates the swap
   inside a native Relate transaction that is rolled back and verified restored.
4. **VERIFY** — exports a portable bundle whose verdict is independently recomputed offline, without an
   LLM or network.

Automatic approval happens only on PASS. BLOCK and UNKNOWN both deny approval, with distinct reasons.

### Explicit non-claims
Not legal certification. Not authenticated training provenance. Not functional equivalence between models.
A metadata mismatch is a policy finding, not proof of wrongdoing. Hashes prove consistency with captured
bytes, not authenticity of upstream claims.

## 4. Users and surfaces
- **Coding agents** via the ModelVeto MCP server (P0) before adding/changing a model dependency.
- **Developers / CI** via the CLI policy gate with nonzero exit on denial (P0).
- **Reviewers and judges** via the interactive web UI (P0) and offline certificate replay (P0).
- Optional: built-in `relate serve --mcp` read-only graph exploration of `data/modelveto.rl`.

## 5. Priorities
**P0 (must ship)**
- Real Hugging Face metadata, revision-pinned, cached.
- Remote GGUF header inspection without downloading weights.
- Multi-source evidence reconciliation (claims, conflicts, gaps preserved).
- Persistent Relate graph (`data/modelveto.rl`) with meaningful Cypher.
- Multi-hop and multi-parent ancestry.
- Deterministic policy engine (PASS/BLOCK/UNKNOWN).
- Transactional replacement with verified rollback.
- Independent certificate replay.
- Interactive frontend (React/TS/Vite/Tailwind/Cytoscape).
- ModelVeto MCP server.
- CLI enforcement.
- Project dependency manifest (explicit file listing application slots) as the P0 project input.

**P1**
- Narrow Python dependency scanner (static AST, literal `from_pretrained` IDs; never executes code).
- Application-level dependency blast radius (reverse impact).
- Baseline vs ancestry-aware scanner comparison.
- Expanded model catalog.
- Hosted demonstration.

**P2**
- Browser WASM workbench (`@relate/relate-wasm`).
- GitHub Actions integration.
- SafeTensors header inspection.
- Additional scanning languages.

**Out of scope:** generic chatbots, enterprise account management, vector search, generalized legal engine,
large-scale inference, dataset-license inheritance as model license, unrestricted live browser fetching.

## 6. Locked technology stack
- Backend: Python 3.12, FastAPI, `relate-db` (Relate Python SDK), Cypher, Pydantic v2, pytest. Managed with uv.
- Ingestion: Hugging Face Hub public HTTP API; `@huggingface/gguf` via a small Node.js bridge; cached,
  revision-pinned evidence.
- Frontend: React, TypeScript, Vite, Tailwind CSS, shadcn/ui where useful, Cytoscape.js.
- Agent integration: ModelVeto MCP server; CLI; optional Relate built-in MCP (read-only).
- Storage: native persistent Relate single-file store `data/modelveto.rl`.
- Not allowed as requirements: paid LLM APIs, external DB servers, Firebase, MongoDB, Neo4j Aura.
Pinned versions: [docs/RESEARCH.md](docs/RESEARCH.md#pinned-versions).

## 7. Judging criteria mapping
| Criterion (points) | What ModelVeto must demonstrate | Primary tasks |
|---|---|---|
| Relate & connected context (30) | Cypher multi-hop/multi-parent ancestry, reverse impact, project-level constraints, native transaction rollback, inspectable persistent `.rl` | MV-003, MV-008, MV-011, MV-025 |
| Functionality & completeness (25) | End-to-end audit → explain → replace → verify on real data | MV-004…MV-019 |
| Usefulness (20) | Agent/CLI gate that prevents policy-incompatible picks; real workflow | MV-014, MV-015, MV-017 |
| Documentation & reproducibility (15) | Pinned evidence, persistent `.rl`, offline verifier, tested clean-clone setup | MV-022, MV-023 |
| Creativity (10) | Reconciling card/tag/header/license evidence; independently replayable decisions | MV-007, MV-013 |

## 8. Submission requirements (verify against official rules before submitting)
- New work within the contest period; disclose reused libraries, third-party tools and significant AI use
  ([docs/AI_USAGE.md](docs/AI_USAGE.md)).
- Public GitHub repo with topic `relate` (required) and `relate-neo4j-hackathon` (recommended); public
  through announcement. **Publishing requires human approval.**
- README: use case, Relate storage mode (single file), why it matters, graph model, setup/run, data location,
  pinned setup, reproducible test/verify commands, evidence provenance, limitations.
- Title, description, repo URL, demo (video ≤ 2 min and/or working link), screenshots, disclosures.
- Do not modify the Relate logo/mascot. No keys in the repo.
Checklist: [docs/DEMO_PLAN.md](docs/DEMO_PLAN.md#submission-checklist).

## 9. Success criteria
- A real (not invented) multi-hop policy finding on pinned public evidence, or — if no compelling
  card-vs-header contradiction exists — a verified ancestry/policy finding with honest gaps.
- One alternative satisfying declared constraints, simulated in a native transaction with verified rollback.
- A judge can clone, set up, run tests, inspect `data/modelveto.rl`, and replay a certificate offline.
