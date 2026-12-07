# ModelVeto Interface Contracts (REST · CLI · MCP · GGUF bridge · manifest)

Contract version: `mv-api/0.3` · Status: **IMPLEMENTED** — CLI (§3), REST (§2, MV-019, `backend/app/api/`) and MCP
(§4, MV-014, `backend/app/mcp/`) over shared operations (`backend/app/api/operations.py`); tested on synthetic tmp
stores and smoke-tested on the real store. OpenAPI: `GET /openapi.json` (typed response models in
`contracts/models.py`: HealthResponse, PolicySummary, ModelDetailResponse, ImpactEntry, ExportCertificateResponse).
Changes from 0.1 (additive): `AuditResult.synthetic`, `SimulationResult.candidate_artifact_id`,
`EvidenceRecord.synthetic`, `FoundationClaim`, reason codes `INACCESSIBLE_PARENT`, `CONTRADICTORY_ANCESTRY_EVIDENCE`,
`FOUNDATION_ROOT_EVIDENCED`, source kind `org_attestation` (POLICY_SPEC mv-policy/0.2).
Changes from 0.2 (additive except `FoundationClaim`, D-028/D-030): `FoundationClaim.assertion` and `.binding`
(required), source kind / claim source `publisher_documentation`, `VerificationStatus.MALFORMED`,
`VerificationResult.modes` / `.refetch`, error code `payload_too_large` (413), `HealthResponse.working_copy` /
`.public_mode`, `ModelReference`, `RepositoryScanResult`, `ReferenceFinding`, `RepositoryAuditResult`; MCP tools
`export_certificate`, `audit_repository`; CLI `scan`, `audit-repo`, `verify --refetch`. Engine 0.3.0.
Additive (2026-12-06, deployment hardening): error code `rate_limited` (HTTP 429, retryable, `Retry-After` header);
`store_busy` (503) is also returned when the in-flight limit or the execution deadline is hit; `verify` returns
`invalid_input` for a path that is not an existing bundle directory inside the certificate directory.
Frontend adoption of these is pending (recorded in `backend/tests/api/test_frontend_contract.py::KNOWN_PENDING`).
Owner: Claude Code. Shared Python types: `backend/app/contracts/models.py` (Pydantic v2; source of truth for field
names). The frontend generates TypeScript types from FastAPI's OpenAPI once MV-019 exists.

All surfaces call the same service layer (`backend/app/api` → services in `policy`, `graph`, `simulation`,
`certificates`). No surface re-implements reasoning.

## 1. Common types (see `contracts/models.py`)
`Verdict` = `PASS|BLOCK|UNKNOWN`; `Reason` (POLICY_SPEC §5); `EvidenceRef`; `GapRef`;
`LineageGraph` = `{nodes: [{id, label, props}], edges: [{source, target, type, props}]}` (Cytoscape-ready);
`AuditResult` = `{decision_id, verdict, approved, subject, policy_id, reasons[], gaps[], lineage, evidence[],
engine_version, evidence_set_sha256}`.
Errors: `{error: {code, message, retryable, details?}}` with codes `invalid_input`, `not_found`,
`source_unavailable`, `policy_invalid`, `store_busy`, `internal`.

**Additive fields (2026-12-06, D-035/D-036; optional, mv-api/0.3 compatible).** `ReplacementCandidate`: `status`
(`approved` = PASS, `requires_review` = UNKNOWN, `rejected` = BLOCK; UNKNOWN is never approved), `failed_constraints`
(sorted categories derived only from the evaluator's non-INFO reasons: `licensing_policy`,
`missing_foundation_evidence`, `incomplete_ancestry`, `unresolved_license_evidence`, `missing_requirement_metadata`,
`incompatible_task`, `incompatible_architecture`, `parameter_limit`, `artifact_format`), `artifact_id`,
`parameter_count`, `architecture`, `task`. `PolicySummary`: `organization_registry` (`OrgRegistryInfo`: id,
organization, `illustrative`, notice, authority, effective_date, sha256; null for registry-free policies),
`accepted_foundation_sources`, `accepted_publisher_assertions`. No response shape changed.

## 2. REST (FastAPI, prefix `/api`)
| Method & path | Body / params | Returns |
|---|---|---|
| `GET /api/health` | — | `{status, engine_version, relate_version, store, store_counts}` |
| `GET /api/policies` | — | `[{id, name, version, sha256, description}]` |
| `GET /api/models/{revision_id}` | path-encoded id | revision, artifacts, claims, gaps, evidence refs |
| `GET /api/lineage/{revision_id}?depth=` | | `LineageGraph` |
| `POST /api/audit/model` | `{repo_id, revision?, policy_id, slot_requirements?}` | `AuditResult` |
| `POST /api/audit/project` | `{application_id}` or `{manifest}` + `policy_id` | `ProjectAuditResult` (per-slot + aggregate) |
| `POST /api/replacements/find` | `{application_id, slot, policy_id, limit≤20}` | `[ReplacementCandidate]` ranked deterministically (D-036: PASS first, then fewer failed-constraint categories, then footprint closest to the replaced model, then fewer open reasons, then id; candidates need only an artifact in an allowed format, so task/architecture/parameter near misses are returned and explained) |
| `POST /api/replacements/simulate` | `{application_id, slot, candidate_revision_id, policy_id}` | `SimulationResult` |
| `POST /api/certificates/export` | `{decision_id}` | `{bundle_path, bundle_sha256}` |
| `POST /api/certificates/verify` | `{bundle_path}` (server-local) or uploaded zip | `VerificationResult` |
| `GET /api/impact/{revision_id}` (P1) | | reverse-impact slots/applications |
Additive: `GET /api/evidence/{evidence_id}` → `EvidenceRecord` (evidence inspector). `GET /api/impact/{id}` is
implemented. `audit/project` with an inline `manifest` is evaluated inside a rolled-back transaction (never persisted).
`certificates/export {decision_id}` works for decisions computed by the running server (bounded registry) and refuses
if the store changed since; bundles go to `MODELVETO_CERT_DIR`. `certificates/verify` accepts only paths inside that
directory. Path parameters are URL-encoded revision ids. Errors use the envelope with HTTP 404/422/500/502/503.
Read endpoints never mutate. `audit/model` for an un-ingested repo may trigger bounded ingestion only when
explicitly allowed by server config (default: offline, return `not_found`).

## 3. CLI (`modelveto`, entry point in `backend/app/cli`)
```
modelveto ingest   --seeds <file> [--max-models N] [--offline]
modelveto audit    <repo_id> [--revision SHA] --policy <id|path> [--json]
modelveto audit-project <manifest.yaml> --policy <id|path> [--json]
modelveto suggest  <manifest.yaml> --slot <name> --policy <id|path> [--limit N] [--json]
modelveto simulate <manifest.yaml> --slot <name> --candidate <repo_id@sha> --policy <id|path> [--json]
modelveto export-cert <decision_id> --out <dir>
modelveto verify   <bundle_dir> [--json]
```
**Implemented (MV-015, `uv run python -m app.cli …` from `backend/`; every store command needs `--store <path.rl>`):**
```
init-synthetic --store S [--force]                      # labeled synthetic scratch store (refuses data/modelveto.rl)
audit <hf:repo@sha | repo@sha | repo --revision SHA> [--policy P] [--json]
audit-project <app:id> [--policy P] [--json]            # 0.1 took a manifest path; use apply-manifest first
apply-manifest <manifest.yaml>                          # writes Application/Slots (refuses data/modelveto.rl)
suggest <app:id> --slot <name> [--limit N] [--json]     # exit 0 if the top candidate is PASS, else 11
simulate <app:id> --slot <name> --candidate <rev> [--export DIR] [--json]   # always rolled back
export-cert (--revision <rev> | --slot <slot:id>) --out DIR
replay <bundle_dir> --store <new.rl>                    # native Relate replay of a VERIFIED bundle
verify <bundle_dir> [--refetch] [--json]                # --refetch: NETWORK, bounded pinned-source comparison
scan <dir> [--json]                                     # static AST scan (no store; code never executed)
audit-repo <dir> [--policy P] [--json]                  # scan + modelveto.yaml/generated manifest + audit (§7)
```
Commands that need a transaction but persist nothing (`audit-repo`) run on a private scratch copy when given the
canonical `data/modelveto.rl`, so its committed bytes never change.
`ingest` belongs to Codex ingestion (MV-004/005) and is not implemented. Default policy: `policy:strict-permissive@1`.

Exit codes: `0` approved (PASS / VERIFIED) · `10` BLOCK · `11` UNKNOWN · `12` certificate not verified ·
`2` usage error · `3` invalid input/policy · `4` source/store unavailable · `1` internal error.
**Any denial is nonzero.** `--json` prints exactly one JSON document on stdout; logs go to stderr.

## 4. ModelVeto MCP server (`backend/app/mcp`, stdio transport first)
Tools (typed input schemas; outputs are the same Pydantic models as REST):
| Tool | Input | Output |
|---|---|---|
| `audit_model` | `{repo_id, revision?, policy_id}` | `AuditResult` |
| `audit_project` | `{manifest_path \| application_id, policy_id}` | `ProjectAuditResult` |
| `audit_repository` | `{repository_path, policy_id}` (inside `MODELVETO_WORKSPACE`) | `RepositoryAuditResult` (§7) |
| `find_replacements` | `{application_id \| manifest_path, slot, policy_id, limit?}` | `[ReplacementCandidate]` |
| `simulate_replacement` | `{application_id, slot, candidate_revision_id, policy_id}` | `SimulationResult` |
| `export_certificate` | `{decision_id}` (from a result on this server) | `ExportCertificateResponse` (path relative to the cert dir) |
| `verify_certificate` | `{bundle_path}` (inside the cert dir) | `VerificationResult` |
Rules: no persistent mutation; structured errors; tool descriptions state that verdicts are policy decision support,
not legal advice; fetched text is returned as data fields, never as instructions. `mcp==2.3.0` (`MCPServer`).
Firewall workflow: `audit_repository`/`audit_project` → `find_replacements` → `simulate_replacement` →
`export_certificate` → `verify_certificate` (`python -m app.mcp.demo` drives it over a real stdio session).
**Concurrency (MEMORY M-025, D-030):** Relate 1.5.0 locks a store exclusively (a second process cannot open it, even
read-only). The REST API and the MCP server therefore serve **private working copies** of the source store
(default `data/modelveto.rl`, `MODELVETO_WORKING_COPY=1`), so both, plus CLI runs, can serve the same canonical store at
once; the canonical file is never opened by a service. Illustrative wiring (`MODELVETO_MANIFESTS`, files under
`data/manifests/` only) is applied to the private copy. **Path inputs:** `manifest_path` and `repository_path` must
resolve (symlinks included) inside `MODELVETO_WORKSPACE` roots (manifests also `data/manifests/`); unset workspace or
`MODELVETO_PUBLIC=1` disables them.

## 4.1 Public deployment rules (REST and MCP)
No endpoint or tool accepts Cypher, fetches sources, or reads arbitrary paths. Certificates, manifests and evidence are
untrusted input: parsed with typed strict models, safe YAML, size caps. `policy_id` (REST body, lineage query, MCP tools)
is selected only by exact id `policy:<name>@<version>` from the shipped registry (`PolicyRegistry`, `GET /api/policies`);
paths and bare names are rejected with `422 policy_invalid` (D-034); file paths remain a trusted-CLI feature.
Bounds live in `app/api/limits.py`
(`Limits`; public defaults in brackets, each overridable by the named environment variable):
- **Explicit CORS**: `MODELVETO_PUBLIC=1` refuses to start unless `MODELVETO_CORS_ORIGINS` lists exact origins
  (`https://host[:port]`, no wildcard, no path); methods GET/POST, header `content-type`, no credentials.
- **Request bodies** [64 KiB public, 256 KiB local] → `413 payload_too_large` (declared or streamed).
- **Rate limits** (public only): per client [60/min, burst 20] and global [600/min] token buckets on `/api/*`
  except `/api/health` → `429 rate_limited` + `Retry-After`. The client key is the TCP peer, or with
  `MODELVETO_TRUSTED_PROXY_HOPS=N` the N-th X-Forwarded-For entry from the right (entries a client writes itself are
  ignored; a header shorter than N falls back to the peer). Tracked clients are bounded (LRU, 10,000).
- **Concurrency and deadlines**: graph work and verification share an in-flight gate [4] and an execution deadline
  [30 s] → `503 store_busy` (retryable). Work that outlives its deadline keeps its slot until it really ends (a Relate
  query cannot be interrupted), so timeouts cannot be used to pile up work. uvicorn caps connections (32, 503 beyond).
- **Certificates**: exports of one decision are deduplicated (the retained bundle is returned); bundles expire
  [1 h], are capped in count [32, oldest evicted] and size [8 MiB, larger exports are deleted and refused], and are swept
  at startup and on every export (only directories with the exporter's name pattern are ever deleted). Verification
  runs off the event loop with an aggregate read cap [16 MiB] and is confined to existing bundle directories inside the
  certificate directory (CERTIFICATE_SPEC §5).
- **No local paths**: health shows only the store file name, exported bundle paths are relative, error messages are
  scrubbed of server paths, internal errors return only the exception type. `/api/health` reads cached counts (no
  graph access).

## 5. GGUF bridge (`tools/gguf-reader`, owner: Codex, MV-006)
Invocation (subprocess from Python, no shell):
`node tools/gguf-reader/src/cli.mjs --url <pinned resolve URL> --max-bytes <n> --timeout-ms <n>`
Stdout: exactly one JSON object:
```json
{"schema": "mv-gguf-header/1", "url": "…/resolve/<sha40>/<path>", "status": "ok",
 "bytes_transferred": 8000000, "requests": 4, "elapsed_ms": 3340,
 "kv_count": 26, "tensor_count": 290, "parameter_count": null,
 "general": {"general.architecture": "qwen2", "general.license": null, "...": "selected general.* keys only"},
 "base_models": [{"index": 0, "name": "…", "repo_url": "…", "organization": "…"}],
 "keys_present": ["general.architecture", "…"],
 "parser": "@huggingface/gguf", "parser_version": "0.4.6"}
```
`status` ∈ `ok|range_not_supported|byte_cap_exceeded|timeout|parse_error|http_error|redirect_refused`.
Requirements: only `https://huggingface.co/…/resolve/<40-hex sha>/…` input URLs; redirects only to HF/HF-CDN hosts;
every response must be HTTP 206 with `Content-Range` (else abort, `range_not_supported`); streaming byte cap;
per-request timeout; tokenizer arrays and tensor infos are never emitted; strings truncated to 4 KiB.

## 6. Project dependency manifest (P0 project input)
`modelveto.yaml` (safe-loaded):
```yaml
application: {id: app:support-bot, name: Support bot, synthetic: true}
slots:
  - name: chat
    model: {repo_id: Qwen/Qwen2.5-0.5B-Instruct-GGUF, revision: 9217f5db79a29953eb74d5343926648285ec7e67,
            artifact: qwen2.5-0.5b-instruct-q2_k.gguf}
    requirements: {task: text-generation, max_params: 1000000000, allowed_formats: [gguf]}
```
Unpinned revisions are allowed in input and resolve to the repository head observed at ingest (`last_seen_sha`);
the CLI reports a note. **Quote revision SHAs** (`revision: '0123…'`): YAML parses an all-digit value as an integer,
which the validator rejects. `application.synthetic` is required. Implemented in `backend/app/policy/manifest.py`.

## 7. Repository scanner (MV-024, `backend/app/scanner`)
`python -m app.cli scan <dir>` / `audit-repo <dir> --store <rl> [--policy …]` (exit 0 PASS · 10 BLOCK · 11 UNKNOWN) /
MCP `audit_repository`. Static AST only (code is never imported or executed); ≤ 5,000 `.py` files, ≤ 1 MiB each,
symlinks and VCS/virtualenv/vendor directories skipped. Supported calls: `*.from_pretrained`, `hf_hub_download`,
`snapshot_download`, `pipeline(model=…)`, `SentenceTransformer`. A reference id/revision/filename resolves from a
string literal or a module-level constant bound exactly once; everything else is `dynamic` (reason recorded);
non-`org/name` literals are `local_path` / `invalid`; branch/tag revisions are not pins.
`RepositoryAuditResult`: `scan`, `manifest_source` (`repository_manifest` when `<dir>/modelveto.yaml` exists, else
`generated_from_scan`, or `none`), `project` (`ProjectAuditResult`, evaluated in a rolled-back transaction),
`findings` (`dynamic_reference`, `local_path`, `invalid_reference`, `not_ingested`, `undeclared_in_manifest`,
`revision_differs_from_manifest`; each denies automatic approval), `notes`, `verdict`, `approved`.
Verdict: BLOCK (project) > UNKNOWN (project or any finding) > PASS. The narrow scanner does not prove absence of
other model loads.
