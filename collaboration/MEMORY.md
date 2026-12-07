# Shared Technical Memory

Durable, verified findings future agents need. Format per entry: ID · date · author · finding · evidence/repro ·
file/commit · status (VERIFIED | PROVISIONAL | SUPERSEDED). No secrets, transcripts or speculation.
On feature branches, propose new entries in your handoff; the coordinator merges them here.

---
**M-001** · 2026-12-06 · Claude Code · VERIFIED
Relate 1.5.0 Python: `relate.connect("x.rl")` creates/opens a single-file store; `with` block close checkpoints;
reopen persists; `read_only=True` reopen works.
Repro: `backend/tests/test_relate_capabilities.py::test_persist_and_reopen`.

**M-002** · 2026-12-06 · Claude Code · VERIFIED
Native transaction pattern: `conn.autocommit = False` → statements run in one tx (reads see uncommitted changes) →
`conn.rollback()` discards; setting `autocommit = True` afterwards is safe. Closing with an open tx rolls back (DOCUMENTED).
Repro: `test_relate_capabilities.py::test_transaction_rollback_restores_logical_state`.

**M-003** · 2026-12-06 · Claude Code · VERIFIED
Cypher on Relate 1.5.0 works for: `-[:T*1..N]->` with `length(p)`, `*0..N`, quantified path patterns
`(()-[:T]->()){1,N}`, `EXISTS { MATCH … }`, `MERGE`, `collect(DISTINCT …)`, `CREATE CONSTRAINT name IF NOT EXISTS FOR
(n:L) REQUIRE n.id IS UNIQUE` (enforced → `relate.IntegrityError`), `SHOW CONSTRAINTS`.
Repro: `test_relate_capabilities.py`.

**M-004** · 2026-12-06 · Claude Code · VERIFIED (docs) / PROVISIONAL (not yet exercised)
Relate connections are thread-bound (`relate.threadsafety == 1`; other-thread use raises `ProgrammingError` kind
`WrongThread`). `.rl` = single writer, no concurrent cross-process reader. Directory stores allow readers beside a writer.
Source: relatedb.ai/docs/guides/embed/python (verified against 1.5.0).

**M-005** · 2026-12-06 · Claude Code · VERIFIED (source read of dist/index.js)
`@huggingface/gguf` 0.4.6 `RangeView.fetchChunk()` sends `Range: bytes=a-b` in 2 MB chunks (max 50 MB buffer) but does
**not** check `response.ok`/status 206. A server ignoring Range would stream the full file. Always pass a custom
`fetch` that requires 206 + `Content-Range`, caps streamed bytes and times out.
Repro: `grep -n "fetchChunk" -A 20 node_modules/@huggingface/gguf/dist/index.js`.

**M-006** · 2026-12-06 · Claude Code · VERIFIED (single sample)
`Qwen/Qwen2.5-0.5B-Instruct-GGUF@9217f5db79a29953eb74d5343926648285ec7e67` `qwen2.5-0.5b-instruct-q2_k.gguf`: header
read needed 4 × 2 MB requests (8,000,000 bytes, ~3.3 s). No `general.license`, no `general.base_model.*`. Card says
`license: apache-2.0`, `base_model: Qwen/Qwen2.5-0.5B-Instruct`. Implication: headers can be multi-MB (tokenizer
arrays) and may lack license/ancestry keys; treat missing keys as absence of evidence.

**M-007** · 2026-12-06 · Claude Code · VERIFIED
Relate CLI prints an anonymous-telemetry notice. Use `DO_NOT_TRACK=1` or `RELATE_TELEMETRY=0` per process (documented);
do not run `relate telemetry off` (global) without owner approval. Under an agent harness the CLI caps printed rows at
100 and defaults piped output to `toon`; pass `--max-rows 0` / `--mode json|envelope` explicitly in scripts.

**M-008** · 2026-12-06 · Claude Code · VERIFIED
Graphify: PyPI package is `graphifyy` (official repo Graphify-Labs/graphify). `graphify update .` and
`graphify extract --code-only` are local AST only. Platform installers add hooks / global skills (see D-011).
Requires Python ≥ 3.11.5 → installed with `uv tool install graphifyy==0.9.127 --python 3.12`.

**M-009** · 2026-12-06 · Claude Code · VERIFIED
Windows/Git Bash: Python printing non-ASCII to a redirected stdout fails with cp1252 `UnicodeEncodeError`. Write files
with `encoding="utf-8"` or set `PYTHONIOENCODING=utf-8`. `TZ=Asia/Kolkata` is not honored by Git Bash `date`; the
system clock is already IST.

**M-010** · 2026-12-06 · Claude Code · VERIFIED (docs)
Instruction loading: Claude Code ignores `AGENTS.md` when a `CLAUDE.md` exists unless imported (`@AGENTS.md`); a
`CLAUDE.local.md` also suppresses direct AGENTS.md loading. Codex concatenates AGENTS.md root→CWD, 32 KiB default cap.
Antigravity loads `AGENTS.md` + `.agents/rules/*.md` (frontmatter `trigger` required) up to repo root. Repo skills:
Claude `.claude/skills/`; Codex and Antigravity `.agents/skills/`.

**M-011** · 2026-12-06 · Claude Code · VERIFIED
Git for Windows on this machine converts LF→CRLF on checkout (system-level `core.autocrlf`). Because policy files,
evidence records and certificate bundles are hashed byte-for-byte, the repo forces LF via `.gitattributes`
(`* text=auto eol=lf`; `*.rl` binary). Hash canonical bytes produced in code, never platform-dependent file reads in
text mode with newline translation (open with `newline=""` or read bytes).

**M-012** · 2026-12-06 · Claude Code · VERIFIED
PyYAML `safe_load` parses an all-digit 40-char SHA as an int. Quote SHAs in YAML; validators must reject non-strings.
Repro: `backend/tests/graph/test_simulation.py::test_manifest_validation_errors`.

**M-013** · 2026-12-06 · Claude Code · VERIFIED
Evidence ids must hash the full validated `EvidenceRecord` (defaults filled, nulls dropped, `id` excluded): build with
`app.contracts.ids.new_evidence_record`. Hashing a partial dict silently yields a different id (graph writer rejects).
Codex's pre-integration `ingestion/records.py::evidence_record` hashes a dict with nulls and without `synthetic`, so its
ids differ; MV-007 re-canonicalizes. Repro: `tests/graph/test_vertical_slice.py::test_writer_rejects_bad_writes`.

**M-014** · 2026-12-06 · Claude Code · VERIFIED
Relate 1.5.0 drops properties set to null (`SET n += row` omits `None` keys); readers must default missing keys.

**M-015** · 2026-12-06 · Claude Code · VERIFIED
Relate 1.5.0: `UNWIND $rows` with map params, `MERGE … ON CREATE SET … ON MATCH SET`, `CASE WHEN $x IN list`,
`labels()`, `properties()`, `EXISTS {}` in WHERE all work; native-tx USES swap + rollback restores a canonical logical
snapshot of the full schema. Repro: `backend/tests/graph/test_simulation.py`.

**M-016** · 2026-12-06 · Claude Code · VERIFIED (synthetic)
320-revision synthetic DAG: dataset load 0.34 s, Q_ANCESTRY_V1 1–2 ms, bounded loader 9 ms, evaluate 2 ms.
Repro: `cd backend && uv run python -m app.fixtures.scale --revisions 320`.

**M-017** · 2026-12-06 · Codex (merged by coordinator) · VERIFIED
GGUF reference `Qwen/Qwen2.5-0.5B-Instruct-GGUF@9217f5db…` q2_k: four 2,000,000-byte range reads, eight HTTP requests
incl. redirects, 26 metadata entries, no license/base-model keys. A HEAD-only pass found all 17 inspected artifacts
initially redirect to `us.aws.cdn.hf.co`. Source: `FEASIBILITY_FINDINGS.md`, `tools/gguf-reader/README.md`.

**M-018** · 2026-12-06 · Codex (merged by coordinator) · VERIFIED (Codex), re-verification in MV-007
Card-vs-GGUF license disagreements: `unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936…` card `llama3.1` vs header
`mit`; `unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d155…` card `apache-2.0` vs header `mit`.

**M-019** · 2026-12-06 · Antigravity (merged by coordinator) · VERIFIED (Vitest + node worker shim)
`@relate/relate-wasm` 1.5.0: `:memory:` RelateDb and multi-hop Cypher work; no explicit transaction rollback API, no
`.rl` loading, no statement timeout. Browser simulations must use isolated copies and never be presented as native
rollback (confirms D-002). Repro: `frontend/src/wasm/__tests__/relateWasmSpike.test.ts`.

**M-020** · 2026-12-06 · Claude Code · VERIFIED (installed package)
`mcp` 2.3.0 removed `mcp.server.fastmcp` (import raises with a migration message): use
`from mcp.server.mcpserver import MCPServer`; `@server.tool(description=…)`, `server.run("stdio")`. Client:
`stdio_client(StdioServerParameters(command, args, env, cwd))` + `ClientSession(read, write)`; `initialize`,
`list_tools`, `call_tool` → `CallToolResult(structured_content, is_error, …)`. Repro: `backend/tests/mcp/`.

**M-021** · 2026-12-06 · Claude Code · VERIFIED
`tools/gguf-reader` needs `npm --prefix tools/gguf-reader ci` in EACH worktree. Without `node_modules` the Python
bridge reports `parse_error` (generic invalid-result fallback), indistinguishable from a real parse failure (B-007).

**M-022** · 2026-12-06 · Claude Code · VERIFIED
Real store from Codex's corpus, built OFFLINE from the raw cache with Codex's own crawl/capture functions:
190 revisions, 17 artifacts, 3,948 evidence, 335 license claims, 360 ancestry claims, 206 DERIVED_FROM, 140 gaps,
0 cache misses, invariants clean, ~2 s. Repro: `python -m app.evidence.corpus` (backend/README.md).

**M-023** · 2026-12-06 · Claude Code · VERIFIED (network, live)
Independent live re-validation (own HTTP + front-matter parsing; GGUF via the guarded bridge): 35/35 checks matched
for the Doey V1 GGUF/intermediate, Meta Llama-3.2-1B-Instruct (README + LICENSE.txt hashes) and both Unsloth DeepSeek
GGUFs (README hashes, card licenses `llama3.1`/`apache-2.0`, headers `mit`, header base models).
Repro: `python -m app.evidence.refetch --store <real.rl> --gguf --revision <id>`.

**M-024** · 2026-12-06 · Claude Code · VERIFIED
Hub `base_model` never pins a commit: every real parent resolves `declared_repo_only` to the head observed by the crawl.
GGUF `general.base_model.N.repo_url` often names an UPSTREAM base (Doey header names Meta directly, skipping the
fine-tune), so a header claim can create a shorter route than the card chain; findings now report the route count.

**M-025** · 2026-12-06 · Claude Code · VERIFIED
Relate 1.5.0 locks a store exclusively: while one process holds a `.rl` open (even read-only), a second process fails
to open it with `OperationalError: storage locked` (read-only and read-write), and on Windows `shutil.copyfile` of the
held file fails with `PermissionError`. Copying an unheld store and opening the copy works. Repro: two processes on one
store (session transcript); handled by D-030 working copies.

**M-026** · 2026-12-06 · Claude Code · VERIFIED
On Windows, `Path.write_text` translates `\n` to `\r\n`; files rewritten that way get CRLF in the working tree although
`.gitattributes` normalizes the index. Policy/manifest/certificate bytes are hashed, so write with `write_bytes`.
Check with `git ls-files --eol` or a byte scan; Git Bash `grep -c $'\r'` counted every line (unreliable).

**M-027** · 2026-12-06 · Claude Code · VERIFIED (network)
Publisher sources for B-004 are stable and independently corroborated: arXiv `html/2502.02737v1` sha256 `5e02bd22…`
on two fetches (Claude) and in Codex's dossier; SmolLM2-135M README@93efa2f `d1ba68ca…`, SmolLM2-360M README@f8027fd
`631f842e…` identical in Claude's capture and Codex's `data/evidence/smollm2-publisher-origin.json`.

**M-028** · 2026-12-06 · Claude Code · VERIFIED
Two builds of the same dataset give different `.rl` bytes but the same logical snapshot (`app.graph.snapshot`);
store reproducibility must be checked logically (data/modelveto.manifest.json).

**M-029** · 2026-12-06 · Claude Code · VERIFIED
FastAPI/Starlette decodes `%2F`/`%3A`/`%40` before routing, so `{revision_id:path}` accepts `encodeURIComponent` ids
(`hf%3Aorg%2Frepo%40sha`). Repro: `backend/tests/api/test_frontend_contract.py`.

**M-030** · 2026-12-06 · Claude Code · VERIFIED
Pydantic v2 lax mode coerces `"yes"` → `True` for `bool`; untrusted containers (certificate manifests) need
`ConfigDict(strict=True)`. Repro: `backend/tests/certificates/test_hardening.py::test_malformed_manifest_containers`.

**M-031** · 2026-12-06 · Claude Code · VERIFIED
`relate-db` 1.5.0 runs on Linux from its `manylinux2014_x86_64` abi3 wheel in `python:3.12-slim` (uv 0.12.5, frozen
no-dev sync): API serves the real store at ≈115–120 MiB RSS under a 512 MiB limit; backend suite 246 passed in the
image. Repro: `docker build -t modelveto-api:preview .` then `docs/DEPLOYMENT.md`.

**M-032** · 2026-12-06 · Claude Code · VERIFIED
The deployment image sets `MODELVETO_PUBLIC/MANIFESTS/WORKING_COPY`; `create_app` reads them when arguments are None,
so running the test suite inside the image without `unset`ting them makes synthetic-store tests fail (manifest names a
real revision). Unset them before `pytest` in the image.

**M-033** · 2026-12-06 · Claude Code · VERIFIED
`npm run test:e2e` needs a synthetic store at `<repo>/.tmp/demo.rl` (`cd backend && uv run python -m app.cli
init-synthetic --store ../.tmp/demo.rl --force`) and uses `backend/.venv/Scripts/python.exe` (Windows only); it also
rewrites the committed `frontend/screenshots/*.png`. Found in a fresh clone.

**M-034** · 2026-12-06 · Claude Code · VERIFIED
The Relate skill bundle extracted from the v1.5.0 binary differs from upstream `surfaces/relate-cli/src/skill/bundle/`
(tag `v1.5.0`) only in `SKILL.md` `version: {{VERSION}}` → `1.5.0` (installer fill); 18 other files byte-identical;
upstream LICENSE blob `f11041a`, no NOTICE file. Re-check after a Relate upgrade.

**M-035** · 2026-12-06 · Claude Code · VERIFIED
`fastapi.testclient.TestClient` re-raises server exceptions by default; tests asserting the 500 envelope need
`TestClient(app, raise_server_exceptions=False)`. Repro: `backend/tests/api/test_public_limits.py`.

**M-036** · 2026-12-06 · Claude Code · VERIFIED (supersedes the provisional hops=1 assumption)
Render (behind Cloudflare) appends three X-Forwarded-For entries after any client-written ones: client as seen by
Cloudflare, Cloudflare edge, Render-internal LB; the app's TCP peer is 127.0.0.1. `MODELVETO_TRUSTED_PROXY_HOPS=3`.
With hops=1 the per-client limit never triggered (key = varying internal LB). Measured with a temporary diagnostic
(`4766e97`, reverted `de8356f`); hosted spoof check passes since `da35caf`.

**M-037** · 2026-12-06 · Claude Code · VERIFIED
Git Bash rewrites arguments that start with `/` when calling Windows executables (`/api/health` became
`C:/Program Files/Git/api/health` in `render.exe services create`). Run Windows CLIs from PowerShell or set
`MSYS_NO_PATHCONV=1`. Render also needs a GitHub *Git Deployment Credential* (Account Settings → Account Security)
to fetch a private repo; GitHub-side app access alone gives `repository URL is invalid or unfetchable`.
