# Research and Verified Capabilities

Verification date: **2026-12-06** (IST). Verified by: Claude Code on Windows 11 (x64).
Legend: **VERIFIED** = executed/observed by us · **DOCUMENTED** = stated in official docs, not yet executed by us ·
**REPORTED** = third-party claim not reproduced · **ASSUMPTION** = untested design assumption.

## Pinned versions
| Component | Version | Status | How verified |
|---|---|---|---|
| Relate CLI | 1.5.0 (windows/amd64) | VERIFIED | Official `install.ps1`, SSHSIG release signature "Good" (ED25519 SHA256:BfnIA0YD…), `relate --version` |
| `relate-db` (Python) | 1.5.0 | VERIFIED | `uv pip install relate-db==1.5.0`; smoke tests below |
| `@relate/relate-wasm` | 1.5.0 | DOCUMENTED | `npm view` only (P2) |
| `@huggingface/gguf` | 0.4.6 (MIT) | VERIFIED | Installed in scratch dir; remote header smoke test |
| Graphify (`graphifyy`) | 0.9.127 | VERIFIED | `uv tool install graphifyy==0.9.127 --python 3.12`; `graphify --help` |
| Python (backend) | 3.12 (uv-managed) | VERIFIED | `uv venv --python 3.12` |
| Node.js / npm | 22.20.0 / 10.9.3 | VERIFIED | `node --version` |
| uv | 0.12.5 | VERIFIED | `uv --version` |
| Git | 2.51.0.windows.2 | VERIFIED | `git --version` |
| FastAPI / Pydantic / pytest / uvicorn / httpx / PyYAML | 0.165.2 / 2.14.4 / 9.2.0 / 0.55.0 / 0.29.0 / 6.0.4 | VERIFIED (install) | Resolved and installed by `uv sync` in `backend/` |
| `mcp` (Python SDK) | 2.3.0 | DOCUMENTED (PyPI) | API to verify in MV-014 |
| Vite / React / TypeScript / Tailwind / Cytoscape | 8.4.1 / 19.3.1 / 7.0.2 / 4.3.5 / 3.35.0 | DOCUMENTED (npm latest) | Antigravity pins on scaffold (MV-016) |
| Codex CLI (local) | 0.159.2 | VERIFIED | `codex --version` |
System Python is 3.10.11 — too old for Graphify (≥3.11.5) and FastAPI 0.165 (≥3.11); not used.

## Verified Relate capabilities (scratch smoke tests, 2026-12-06)
Scripts lived outside the repo; the equivalent regression test is `backend/tests/test_relate_capabilities.py`.
- **VERIFIED** `relate.connect("x.rl")` creates a single-file store; close checkpoints; reopen sees data; read-only
  reopen works (`read_only=True`).
- **VERIFIED** variable-length traversal `-[:DERIVED_FROM*1..10]->` with `length(p)`; multi-parent ancestry
  returned all parents; quantified path pattern `(()-[:DERIVED_FROM]->()){1,10}` works.
- **VERIFIED** `[:DERIVED_FROM*0..10]` from `Application` collecting licenses across closure.
- **VERIFIED** native transaction: `conn.autocommit = False` → in-transaction reads see the swapped dependency →
  `conn.rollback()` restores the original edge set (logical comparison before/during/after).
- **VERIFIED** `CREATE CONSTRAINT … IF NOT EXISTS FOR (n:L) REQUIRE n.id IS UNIQUE` is enforced
  (duplicate `CREATE` raises `relate.IntegrityError`, gql_status `42000`); `SHOW CONSTRAINTS` lists it.
- **VERIFIED** `MERGE` idempotent; `WHERE EXISTS { MATCH (n)-[:DERIVED_FROM*1..10]->(n) }` detects cycles.
- **VERIFIED** `relate clone a.rl b.rl`, `relate info --database b.rl --json` (cold read: counts, constraints),
  `relate --read-only --mode envelope` one-shot query.
- **VERIFIED** the CLI prints "relate collects anonymous usage metrics; disable anytime: relate telemetry off".
  Opt-out per process: `DO_NOT_TRACK=1` or `RELATE_TELEMETRY=0` (DOCUMENTED). We do not change global settings.
- **DOCUMENTED** connections are thread-bound (`relate.threadsafety == 1`, `WrongThread` error); `.rl` stores allow
  one writer and no concurrent read-only opener from another process (directory stores do allow readers).
- **DOCUMENTED** Python errors: `ProgrammingError`, `DataError`, `IntegrityError`, `OperationalError` with
  `gql_status`, `stage`, `retryable`; `cursor.consume()` → `ResultSummary` (bookmark, plan, notifications);
  `EXPLAIN`/`PROFILE` supported.
- **DOCUMENTED** `relate serve --mcp stdio --database X.rl --read-only` exposes Relate's own MCP (read-only graph
  exploration); `relate skill install --agent <claude-code|codex|antigravity|…>` writes into **home** directories
  (`~/.claude/skills/relate`, `~/.codex/skills/relate`, `~/.gemini/antigravity/skills/relate`).
- **DOCUMENTED** Cypher: openCypher TCK is the contract (coverage reported, not gated); Cypher 25 features
  (QPP, label expressions, `CALL {}` subqueries, `EXISTS/COUNT/COLLECT` subqueries). Do not assume every Neo4j
  procedure exists (e.g. APOC is not documented).
- **DOCUMENTED (P2)** WASM: `new RelateDb()` in-memory, `RelateDb.open("opfs://…")` durable in a dedicated worker;
  not native `.rl` storage. Brief noted no explicit multi-statement transaction API in WASM — recheck if P2 starts.

## Verified GGUF capabilities
- **VERIFIED** `gguf(url, { fetch })` accepts a custom `fetch`; overloads support `typedMetadata` and
  `computeParametersCount`; `additionalFetchHeaders` exists.
- **VERIFIED (source read)** it fetches sequential 2 MB Range chunks (`HTTP_CHUNK_SIZE = 2e6`), internal buffer up
  to 50 MB (`HTTP_TOTAL_MAX_SIZE`), limits arrays (1e6), strings (1e7), KV count (1e5).
- **VERIFIED (source read) — security-relevant:** `fetchChunk()` does **not** check `response.status` or that the
  response is a 206 partial; if a server ignored `Range`, `response.arrayBuffer()` would read the entire file.
  Our bridge wraps `fetch` to require 206 + `Content-Range` and to enforce a streaming byte cap.
- **VERIFIED** real remote read: `Qwen/Qwen2.5-0.5B-Instruct-GGUF@9217f5db79a29953eb74d5343926648285ec7e67`,
  file `qwen2.5-0.5b-instruct-q2_k.gguf`: 4 requests, 8,000,000 bytes transferred, ~3.3 s, `kv_count` 26.
  `general.*` keys present: architecture, type, name, version, finetune, size_label, file_type, quantization_version.
  **No `general.license` and no `general.base_model.*` keys in this file.** One data point only; do not generalize.
- Hub API for that repo (same date): `sha` = `9217f5db…`, tag `license:apache-2.0`, `cardData.license` = `apache-2.0`,
  `cardData.base_model` = `Qwen/Qwen2.5-0.5B-Instruct`.

## Agent instruction loading (official docs, 2026-12-06)
- **Claude Code** (code.claude.com/docs/en/memory): reads `CLAUDE.md`; reads `AGENTS.md` only when no CLAUDE.md
  exists (v2.1.277+). `@path` imports are expanded (relative to the importing file, max 4 hops). We use a
  `CLAUDE.md` containing `@AGENTS.md`. `.agents/` is not read by Claude Code. Project skills: `.claude/skills/`.
- **Codex** (developers.openai.com/codex/guides/agents-md): concatenates `AGENTS.md` (or `AGENTS.override.md`)
  from repo root down to CWD; default cap `project_doc_max_bytes` 32 KiB. Repo skills: `.agents/skills` in each
  directory from CWD up to repo root.
- **Antigravity** (antigravity.google/docs/rules, /docs/skills): loads `AGENTS.md`/`GEMINI.md`, `.agents/AGENTS.md`,
  and `.agents/rules/*.md` (frontmatter `trigger` required) at the workspace folder and parents up to repo root;
  workspace skills at `.agents/skills/`. No subfolder rules below the workspace folder.
- **Relate skill** project-scoped copies are documented as valid (`.claude/skills/`, `.codex/skills/`,
  `.agents/skills/`), but `relate skill list/check` only inspect home directories.

## Graphify (graphifyy 0.9.127)
- **VERIFIED** PyPI `graphifyy` project URLs point to `github.com/Graphify-Labs/graphify` (official). PyPI name
  `graphify` returned no package data (not installed; avoid).
- **VERIFIED** `graphify update <path>` re-extracts code (AST, no LLM); `graphify extract --code-only` indexes code
  locally without an API key; doc/paper/image semantic extraction requires an LLM backend (not used by default).
- **VERIFIED** `.graphifyignore` uses gitignore syntax, merged after `.gitignore` (can only exclude more).
- **VERIFIED (sandbox)** `graphify codex install` appends an AGENTS.md section **and** writes `.codex/hooks.json`
  (PreToolUse); `graphify antigravity install` writes `.agents/rules/graphify.md`, `.agents/workflows/graphify.md`
  and a skill into the **global** `~/.gemini/config/skills/graphify`; `graphify claude install` adds a PreToolUse hook.
  Not run in this repo (D-011).

## Hugging Face sources (to be exercised in MV-004/MV-005)
- Model card metadata (`base_model` scalar or list, `base_model_relation`, `license`, `license_name`, `license_link`)
  — docs.huggingface.co/hub/model-cards. **DOCUMENTED**; field coverage on real data is unmeasured.
- Hub API `GET https://huggingface.co/api/models/{repo_id}` returns `sha`, `tags`, `cardData`, `siblings`
  (**VERIFIED** for one repo). Revision-pinned file URLs: `https://huggingface.co/{repo}/resolve/{sha}/{path}`
  (**VERIFIED** for GGUF Range reads).
- GGUF spec keys `general.license`, `general.license.name`, `general.license.link`, `general.base_model.count`,
  `general.base_model.{N}.name|organization|repo_url`, `general.source.*` — ggml `docs/gguf.md`. **DOCUMENTED**;
  presence in real files is sparse in our single sample.
- Rate limits: unauthenticated Hub API is rate limited; exact current limits not verified — implement backoff on
  429 and cache aggressively (ASSUMPTION until measured).

## Competitive context (from the planning brief — REPORTED, recheck before citing)
- Witness (devpost): minimal graph witnesses, rollback trials, browser replay; reported "57,645 → 22 relationships".
- BlastRadius (devpost): agent patch impact + invariant testing with rollback.
- amagi-weights (PyPI): already parses GGUF and ancestry and evaluates license policies → **do not claim first GGUF
  or first lineage scanner.**
- Pinhole, credit-trail / foxgraph: reported transitive findings / license inheritance; not rechecked.
- ModelBOM / WeightGuard: names with prior overlap; avoid.
- Tesseract Semantics (Nov 30, 2026): reports 2,627 of 17,289 declared Llama/Gemma derivatives (15.2%) with tags
  omitting upstream terms. Metadata drift, not legal violations. **Not reproduced**; cite only with our own numbers.

## Open questions (to resolve with evidence, not assumption)
- Real prevalence of `general.license` / `general.base_model.*` in GGUF headers across the demo corpus (MV-006/021).
- Typical GGUF header sizes (tokenizer arrays can be many MB; our sample needed 8 MB). Byte cap default 16 MB is
  PROVISIONAL.
- Python MCP SDK 2.3.0 API surface (MV-014).
- Relate performance for closure queries at 300–1,000 revisions (MV-008).
