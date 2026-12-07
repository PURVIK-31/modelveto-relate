# ModelVeto backend

Python 3.12 (uv) · `relate-db` 1.5.0 · Pydantic v2 · FastAPI · `mcp` 2.3.0 · pytest. Module boundaries:
`docs/ARCHITECTURE.md`. Contracts: `docs/API_CONTRACT.md` (mv-api/0.3), `docs/POLICY_SPEC.md` (mv-policy/0.3),
`docs/CERTIFICATE_SPEC.md`, `docs/GRAPH_SCHEMA.md`.

```
cd backend
uv sync                 # creates .venv from uv.lock (pinned)
uv run pytest -q        # offline tests (network tests excluded; run with -m network)
uv run ruff check .
export DO_NOT_TRACK=1   # PowerShell: $env:DO_NOT_TRACK=1
```
Tests use `tmp_path` stores, never `data/modelveto.rl`. The GGUF refetch path needs `npm --prefix ../tools/gguf-reader ci`.

## Canonical real store (no cache, no network)
`data/modelveto.rl` holds **real public evidence only** (253 pinned revisions, 6,029 evidence records; no application
wiring, nothing synthetic). It is rebuilt offline from the committed, redistributable evidence snapshot; the graph
content is reproducible (logical snapshot recorded in `data/modelveto.manifest.json`), the `.rl` bytes are not.
```
uv run python -m app.evidence.corpus --store ../data/modelveto.rl --force \
  --evidence-snapshot ../data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json
uv run python -m app.graph.snapshot ../data/modelveto.rl     # == logical_snapshot_sha256 in the manifest
```
Snapshot provenance: Codex's pinned captures (MV-004/005/006) plus reviewed publisher documents
(`data/evidence/publisher-origin/`); license-file text is withheld (URL + hash kept). Regenerating the snapshot from raw
caches: `corpus.py` docstring (`--snapshot <json>=<cache> … --records … --export-snapshot …`).

## Real AUDIT → EXPLAIN → REPLACE → VERIFY (illustrative application wiring over real evidence)
```
cp ../data/modelveto.rl ../.tmp/demo.rl && D=../.tmp/demo.rl          # never write the canonical store
uv run python -m app.cli apply-manifest ../data/manifests/demo-local-assistant.yaml --store $D
uv run python -m app.cli audit-repo ../examples/local-assistant --store ../data/modelveto.rl   # BLOCK (exit 10)
uv run python -m app.cli audit hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba --store $D
uv run python -m app.cli suggest app:demo-local-assistant --slot chat --store $D --policy publisher-documented-origin
uv run python -m app.cli simulate app:demo-local-assistant --slot chat --store $D --policy publisher-documented-origin \
  --candidate hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c --export ../.tmp/cert-135m
uv run python -m app.cli verify ../.tmp/cert-135m                    # integrity + recomputation (offline)
uv run python -m app.cli verify ../.tmp/cert-135m --refetch          # + pinned-source refetch (NETWORK, bounded)
uv run python -m app.cli replay ../.tmp/cert-135m --store ../.tmp/replay-135m.rl   # native Relate replay
```
Results (2026-12-06): Doey BLOCK (`llama3.2` at meta-llama/Llama-3.2-1B-Instruct, 2 declared routes) under both
policies; Doey → SmolLM2-135M-Instruct-GGUF is BLOCK → **PASS** under `policy:publisher-documented-origin@1` and
BLOCK → UNKNOWN under `policy:strict-permissive@1` (root has publisher documentation, no organization attestation);
SmolLM2-360M-Instruct-GGUF stays UNKNOWN (its revision declares no Hub task). Committed, verified certificates:
`data/certificates/real/`.

## Model coverage, scenarios and the illustrative organization registry (2026-12-06)
```
uv run python -m app.evidence.coverage --store ../data/modelveto.rl --policy strict-permissive --policy publisher-documented-origin
uv run python -m app.simulation.scenarios --store ../data/modelveto.rl --manifests ../data/manifests   --policy strict-permissive --policy publisher-documented-origin [--certs ../.tmp/certs --cert-policy policy:publisher-documented-origin@1]
uv run python -m app.evidence.compare --old <old.rl> --new ../data/modelveto.rl --manifests ../data/manifests   --policy strict-permissive --policy publisher-documented-origin --out ../.tmp/cmp.json
uv run python -m app.cli audit <rev> --store ../data/modelveto.rl --policy acme-illustrative-strict   # ILLUSTRATIVE
```
`policy:acme-illustrative-strict@1` trusts only the fictional registry `data/org-registries/acme-illustrative.yaml`,
applied inside a rolled-back transaction (scratch copy for the CLI); no store ever commits it (D-035). Report:
`MODEL_COVERAGE_REPORT.md`.

## REST API (MV-019) and MCP server (MV-014)
Both serve a **private working copy** of the store (Relate locks a store exclusively; MEMORY M-025), so they can run at
the same time on the canonical store. Illustrative wiring is applied to the copy via `MODELVETO_MANIFESTS`.
```
MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml uv run uvicorn app.api.main:app --port 8000  # /docs
MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml MODELVETO_WORKSPACE=../examples uv run python -m app.mcp
uv run python -m app.mcp.demo        # real stdio client: audit_repository → audit_project → find_replacements →
                                     # simulate_replacement → export_certificate → verify_certificate
```
Public deployment: `MODELVETO_PUBLIC=1` (no local paths in responses, no filesystem-path inputs); request bodies are
capped; no endpoint accepts Cypher or fetches sources (API_CONTRACT §4.1).
MCP client configuration (absolute paths; adjust to your checkout):
```jsonc
// Claude Code: .mcp.json   ·   Antigravity / other JSON-config clients: same shape
{"mcpServers": {"modelveto": {"command": "uv", "args": ["run", "--directory", "<repo>/backend", "python", "-m", "app.mcp"],
  "env": {"MODELVETO_MANIFESTS": "data/manifests/demo-local-assistant.yaml", "MODELVETO_WORKSPACE": "<repo>/examples",
          "DO_NOT_TRACK": "1"}}}}
```
```toml
# Codex: ~/.codex/config.toml
[mcp_servers.modelveto]
command = "uv"
args = ["run", "--directory", "<repo>/backend", "python", "-m", "app.mcp"]
env = { MODELVETO_MANIFESTS = "data/manifests/demo-local-assistant.yaml", MODELVETO_WORKSPACE = "<repo>/examples", DO_NOT_TRACK = "1" }
```

## Synthetic demonstration (labeled synthetic; separate scratch store)
```
uv run python -m app.cli init-synthetic --store ../.tmp/demo-syn.rl --force
uv run python -m app.fixtures.scale --revisions 320                 # traversal timings (synthetic)
```
Every result over synthetic data is labeled synthetic and says nothing about any real model.

## Modules
`graph/` schema, store, writer, invariants I1–I10, Cypher templates, snapshots · `policy/` loader, license table,
pure evaluator, manifest, audit service · `evidence/` MV-007 reconciliation, foundation-origin binding, publisher
capture, corpus/snapshot builder, bounded fetcher, store refetch · `simulation/` · `certificates/` export, offline
verifier, bundle refetch, native replay · `scanner/` MV-024 AST scanner + repository audit · `api/` REST + shared
operations + working-copy worker · `mcp/` stdio server + demo driver · `cli/`. `ingestion/` is Codex-owned.
