# ModelVeto Graph Schema (Relate application graph)

Schema version: `mv-graph/0.2` · Status: **IMPLEMENTED on synthetic fixtures** (shared contract, owner: Claude Code).
Engine: Relate 1.5.0 via `relate-db` 1.5.0. Implementation: `backend/app/graph/` (MV-003); loaded and checked against
I1–I10 by `backend/tests/graph/test_vertical_slice.py` on tmp_path stores. Not yet exercised on real evidence.

**Changes from 0.1 (2026-12-06, D-013 rev. 2 / D-022):** `FoundationClaim` label; `org_attestation` source kind;
`StoreMeta` node (corpus marker for I10); `USES.artifact_id`; `ModelRepository.fetch_status` adds `private`,
`not_fetched` (stub for a declared parent never fetched); `AncestryClaim.parent_repo_id` is the plain Hub repo id
(`owner/name`); I5 and I10 restated; `root_status` is informational only (the engine derives root status).

## 1. Design principles
1. **Evidence-centered.** Every assertion traces to an immutable `SourceEvidence` node (URL, revision, field,
   raw value, content hash, parser version, retrieval time).
2. **Claims, not facts.** Publisher declarations, Hub tags, artifact (GGUF) declarations and license files are
   separate claims. Contradictions are preserved (`CONFLICTS_WITH`), never normalized away.
3. **Repository ≠ revision ≠ artifact.** Policy evaluates revisions; artifacts carry their own evidence.
4. **Honest unknowns.** Missing data becomes an `EvidenceGap`, never an implicit "independent" or "OK".
   A revision with no declared parent is an *undeclared root*, not a proven foundation model.
5. **Revision pinning.** Evidence is pinned to the commit SHA it was read at. A parent declared only by repo
   name is recorded with `parent_basis = "declared_repo_only"` and resolved to the head observed at fetch time.
6. **Derived edges are explainable.** `DERIVED_FROM` (used for fast Cypher traversal) is materialized from
   `AncestryClaim`s and carries their IDs. It is never created without a backing claim.

## 2. Identifiers (stable, deterministic)
| Entity | ID format | Example |
|---|---|---|
| Application | `app:<slug>` | `app:support-bot` |
| DependencySlot | `slot:<app-slug>/<slot-name>` | `slot:support-bot/chat` |
| ModelRepository | `hf:<owner>/<name>` | `hf:Qwen/Qwen2.5-0.5B-Instruct-GGUF` |
| ModelRevision | `hf:<owner>/<name>@<sha40>` | `hf:Qwen/Qwen2.5-0.5B-Instruct-GGUF@9217f5db…` |
| Artifact | `art:<owner>/<name>@<sha40>/<path>` | `art:Qwen/…@9217f5db…/qwen2.5-0.5b-instruct-q2_k.gguf` |
| SourceEvidence | `ev:<sha256(canonical full record, defaults filled, nulls and id dropped)>` — build with `contracts.ids.new_evidence_record` | `ev:3f1a…` |
| LicenseClaim | `lc:<sha256([subject_id, asserted_by, value_raw, sorted evidence_ids])>` (`contracts.ids`) | |
| AncestryClaim | `ac:<sha256([child_id, parent_repo_id, relation, sorted evidence_ids])>` | |
| FoundationClaim | `fc:<sha256([subject_id, asserted_by, assertion, binding, basis, sorted evidence_ids])>` | |
| EvidenceGap | `gap:<sha256([subject_id, kind, detail_key])>` | |
| Policy | `policy:<name>@<version>` | `policy:strict-permissive@1` |
| PolicyRule | `rule:<policy-name>@<version>/<rule-key>` | `rule:strict-permissive@1/license-allowlist` |
| DependencyDecision | `dec:<sha256(subject, policy, evidence set hash, engine version, kind)>` | |

Repository names are case-preserved as returned by the Hub API. Canonical JSON for hashing:
UTF-8, sorted keys, no insignificant whitespace, no floats in hashed records (see CERTIFICATE_SPEC §3).

## 3. Node labels and properties
Types: `str`, `int`, `bool`, `datetime` (ISO-8601 UTC string), `list<str>`. `?` = nullable.

### Application
`id`, `name`, `description?`, `synthetic: bool` (true when wiring is illustrative, even if model evidence is real),
`manifest_sha256?`.

### DependencySlot
`id`, `name`, `task?` (HF pipeline tag), `max_params?: int`, `allowed_architectures?: list<str>`,
`allowed_formats?: list<str>` (e.g. `gguf`, `safetensors`), `notes?`.

### ModelRepository
`id`, `repo_id`, `host` (`huggingface`), `gated?: bool|str`, `private?: bool`, `pipeline_tag?`, `library_name?`,
`last_seen_sha?`, `fetch_status` (`ok`|`not_found`|`gated`|`private`|`error`|`not_fetched`), `synthetic?`.

### ModelRevision
`id`, `repo_id`, `revision_sha` (40-hex), `resolved: bool`, `pinned_basis` (`fetched_at_sha`|`head_at_fetch`),
`retrieved_at: datetime`, `pipeline_tag?`, `architecture?`, `param_count?: int`, `param_count_source?`,
`synthetic?: bool`. (`root_status` from 0.1 is not stored; the engine derives it from claims — POLICY_SPEC §4.2.)

### Artifact
`id`, `path`, `format` (`gguf`|`safetensors`|`other`), `size_bytes?: int`, `lfs_sha256?`,
`header_status` (`not_inspected`|`ok`|`range_not_supported`|`byte_cap_exceeded`|`timeout`|`parse_error`|`http_error`).

### SourceEvidence (immutable once written)
`id`, `source_kind` (`hub_api`|`model_card`|`license_file`|`config_json`|`adapter_config`|`gguf_header`),
`url`, `revision_sha?`, `field` (e.g. `cardData.base_model`, `general.license`), `raw_value` (string, ≤ 4 KiB,
truncated flag), `raw_truncated: bool`, `normalized_value?`, `content_sha256` (hash of fetched bytes or excerpt),
`retrieved_at`, `parser`, `parser_version`, `status` (`ok`|`missing`|`unparseable`|`unavailable`|`truncated`),
`bytes_read?: int`.

### LicenseClaim
`id`, `subject_id`, `asserted_by` (`hub_tag`|`model_card`|`license_file`|`gguf_header`), `value_raw`,
`value_normalized?` (license key from the policy's normalization table, e.g. `apache-2.0`, `llama3`, `gemma`),
`recognized: bool`, `status` (`ok`|`unsupported_expression`|`unparseable`).

### AncestryClaim
`id`, `child_id` (ModelRevision), `parent_repo_id`, `relation` (`finetune`|`adapter`|`merge`|`quantized`|`unknown`),
`asserted_by` (`model_card`|`adapter_config`|`gguf_header`|`hub_api`), `parent_basis`
(`pinned_by_source`|`declared_repo_only`), `ordinal?: int` (GGUF `general.base_model.N`).

### FoundationClaim
`id`, `subject_id` (ModelRevision), `asserted_by` (`org_attestation`|`publisher_documentation`), `assertion`
(`attested_root`|`pretraining_declared`|`training_mentioned`|`derivation_declared`), `binding`
(`org_asserted`|`exact_revision`|`cited_by_exact_revision`|`unbound`), `basis` (≤ 512 chars; the attestation text or
the verbatim publisher excerpt). Derived from evidence by the reconciliation (never written directly; mv-graph 0.2
schema, engine 0.3). Whether it establishes a root is decided by POLICY_SPEC §4.3; it never auto-approves.

### StoreMeta
Single node `{id: 'store-meta', corpus: 'synthetic'|'real', schema_version}` created by `GraphStore.ensure_schema`.

### EvidenceGap
`id`, `subject_id`, `kind` — one of: `missing_license`, `missing_parent_declaration`, `unresolved_parent`,
`unavailable_source`, `unsupported_license_expression`, `unparseable_source`, `traversal_limit`, `cycle_detected`,
`missing_slot_metadata`; `detail`, `detected_at`.

### Policy / PolicyRule
Policy: `id`, `name`, `version: int`, `content_sha256`, `description`.
PolicyRule: `id`, `key`, `kind` (see POLICY_SPEC), `params_json` (canonical JSON string).

### DependencyDecision
`id`, `kind` (`audit`|`simulation`), `verdict` (`PASS`|`BLOCK`|`UNKNOWN`), `approved: bool`, `policy_id`,
`engine_version`, `schema_version`, `evidence_set_sha256`, `created_at`, `certificate_sha256?`.
Simulation decisions are **not persisted** inside the rolled-back transaction; results are captured in memory
and may be persisted afterwards as a separate committed record (MV-011 decides).

## 4. Relationships and cardinality
| Relationship | From → To | Cardinality | Properties |
|---|---|---|---|
| `HAS_SLOT` | Application → DependencySlot | 1 → 1..* | — |
| `USES` | DependencySlot → ModelRevision | exactly 1 per slot | `artifact_id?` (pinned artifact), `since?` |
| `HAS_REVISION` | ModelRepository → ModelRevision | 1 → 1..* | — |
| `HAS_ARTIFACT` | ModelRevision → Artifact | 1 → 0..* | — |
| `HAS_EVIDENCE` | ModelRevision/Artifact/ModelRepository → SourceEvidence | 1 → 0..* | — |
| `HAS_CLAIM` | ModelRevision/Artifact → LicenseClaim/AncestryClaim/FoundationClaim | 1 → 0..* | — |
| `SUPPORTED_BY` | LicenseClaim/AncestryClaim/FoundationClaim → SourceEvidence | 1 → 1..* | — |
| `DECLARES_PARENT` | AncestryClaim → ModelRepository | exactly 1 | — |
| `DERIVED_FROM` | ModelRevision → ModelRevision | 0..* parents (multi-parent allowed) | `relation`, `claim_ids: list<str>`, `parent_basis` |
| `CONFLICTS_WITH` | LicenseClaim → LicenseClaim | symmetric pair, same subject or same revision+artifact | `reason` |
| `HAS_GAP` | any subject → EvidenceGap | 1 → 0..* | — |
| `HAS_RULE` | Policy → PolicyRule | 1 → 1..* | — |
| `EVALUATED` | DependencyDecision → DependencySlot/ModelRevision | 1 → 1 | — |
| `UNDER_POLICY` | DependencyDecision → Policy | 1 → 1 | — |
| `CITES` | DependencyDecision → SourceEvidence/LicenseClaim/AncestryClaim/EvidenceGap | 1 → 0..* | `role` |
| `VIOLATES` | DependencyDecision → PolicyRule | 1 → 0..* | `subject_id` |

Artifact claims are attached to the Artifact; policy evaluation considers artifact claims of the artifact the slot
pins (`USES.artifact_id`), or of all artifacts of the target revision when none is pinned (D-022).

## 5. Invariants (checked by tests in MV-003; violations are bugs)
- I1: `id` unique per label (enforced with `CREATE CONSTRAINT … REQUIRE n.id IS UNIQUE` — verified enforced in Relate 1.5.0).
- I2: Every `SourceEvidence` is immutable: re-ingestion with different content creates a new node, never `SET`s.
- I3: Every `DERIVED_FROM` has non-empty `claim_ids`, each an existing `AncestryClaim` whose child/parent match.
- I4: Every `DependencySlot` has exactly one `USES` edge (outside an open simulation transaction).
- I5: A `ModelRevision` with no `AncestryClaim` has a `FoundationClaim` or a `missing_parent_declaration` /
  `unavailable_source` / `unparseable_source` gap (honest unknowns are materialized).
- I6: Every `LicenseClaim`/`AncestryClaim`/`FoundationClaim` has ≥ 1 `SUPPORTED_BY` evidence edge.
- I7: Two `ok` LicenseClaims on the same subject with different `value_normalized` are linked by `CONFLICTS_WITH`.
- I8: `ModelRevision.revision_sha` matches `^[0-9a-f]{40}$` when `resolved = true`.
- I9: Cycles in `DERIVED_FROM` are allowed in storage only as recorded data errors: every cycle member has a
  `cycle_detected` gap (`GraphWriter.record_cycle_gaps`); the engine returns UNKNOWN and never loops.
- I10: `StoreMeta.corpus` is `synthetic` or `real`; in a synthetic store every repository/revision/artifact/evidence/
  application has `synthetic = true`; in a real store none of them do (applications may be illustrative). The writer
  refuses to load a dataset whose corpus or flags disagree with the store.

## 6. Reference queries (conceptual; exact text verified in MV-008)
All parameterized; traversal depth bounded by policy `max_depth`.
```cypher
// Transitive ancestry with hop counts (verified pattern shape on Relate 1.5.0)
MATCH p = (m:ModelRevision {id: $id})-[:DERIVED_FROM*1..12]->(anc:ModelRevision)
RETURN anc.id AS id, length(p) AS hops, [r IN relationships(p) | r.relation] AS relations

// Reverse impact: which application slots transitively depend on a revision
MATCH (app:Application)-[:HAS_SLOT]->(s:DependencySlot)-[:USES]->(:ModelRevision)
      -[:DERIVED_FROM*0..12]->(x:ModelRevision {id: $id})
RETURN DISTINCT app.id, s.id

// Cycle detection (verified on Relate 1.5.0)
MATCH (n:ModelRevision) WHERE EXISTS { MATCH (n)-[:DERIVED_FROM*1..12]->(n) } RETURN n.id

// License claims across the closure, including contradictions
MATCH (m:ModelRevision {id: $id})-[:DERIVED_FROM*0..12]->(x:ModelRevision)
OPTIONAL MATCH (x)-[:HAS_CLAIM]->(lc:LicenseClaim)
RETURN x.id, collect(lc {.value_normalized, .asserted_by, .status, .id}) AS claims
```
Quantified path patterns (`(()-[:DERIVED_FROM]->()){1,12}`) also worked in the smoke test and may be used.

## 7. Store and process rules
- One writer connection per store (Relate single-writer; `.rl` cannot be read by another process while written).
- Connections are thread-bound (`relate.threadsafety == 1`): the API routes all graph calls to one worker thread.
- Tests and worktrees use their own stores under `.tmp/` or pytest `tmp_path`.
- `data/modelveto.rl` is regenerated only by the coordinator from real ingestion; it is never hand-edited.
