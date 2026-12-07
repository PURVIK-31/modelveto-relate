# ModelVeto Verification Bundle ("certificate") Specification

Format version: `mv-cert/0.1` · Status: **IMPLEMENTED on synthetic fixtures** (shared contract, owner: Claude Code).
Export: MV-012 `backend/app/certificates/export.py`. Independent verifier: MV-013 `backend/app/certificates/verify.py`
(imports no Relate/graph code). Tests: `backend/tests/certificates/` (Codex: further adversarial tests).

**Implementation notes (2026-12-06):** evidence files are named `evidence/<sha256>.json` (the id without the `ev:`
prefix, because `:` is invalid in Windows file names) and contain canonical JSON with null fields omitted.
`graph.json` = `{"format": "mv-cert-graph/0.1", "evaluations": [{"role", "kind", "input", "result"}]}` where
`input` is the exact `EvaluationInput` (closure revisions, artifacts, repositories, claims, gaps, slot, frontier)
and `result` is the claimed `{decision_id, verdict, approved, reasons}`. Audit bundles have one evaluation
(`role: audit`); simulation bundles have `original` and `candidate`. `cert.json` adds `decision.role`,
`synthetic`, and per-source `synthetic`; `parsers` is a sorted list of `name@version`. `created_at` is an explicit
export argument: same store state + policy + `created_at` ⇒ byte-identical bundle. Closure re-derivation (§5 step 4)
uses the evidence field conventions in `backend/app/evidence/fields.py`.

## 1. Purpose and honest scope
A bundle lets anyone **recompute** a ModelVeto decision offline from captured evidence using trusted local
verification code. It does not require an LLM, the network, or the original `.rl` store.

| Property | Provided? |
|---|---|
| **Integrity**: bundle contents are internally consistent and unmodified since hashing | Yes (hash checks) |
| **Recomputation**: the claimed verdict follows from the captured evidence under the stated policy | Yes (verifier re-evaluates) |
| **Completeness**: every ancestor referenced by captured ancestry claims is present or recorded as a gap | Yes (closure re-derived) |
| **Source authentication**: the bundle was produced by a specific party | **No** (unsigned in v0.1) |
| **Truth of upstream claims**: model cards / headers are accurate about real training lineage | **No** |
| Optional: re-fetch pinned sources and compare hashes (network) | Yes, opt-in (`verify --refetch`, bounded) |

### 1.1 Explicit limitation (owner requirement, 2026-12-06)
**A fully rewritten, self-contained certificate with recomputed hashes cannot independently prove source
completeness or authenticity.** Whoever controls the bundle can remove evidence records together with the claims and
ancestors they imply, or fabricate records, and recompute every hash consistently; both the offline verifier and the
native replay will then accept it, because they can only check that the bundle is internally consistent and that the
decision follows from it. What the checks DO detect: modified bytes (TAMPERED), referenced-but-missing evidence
(MISSING_EVIDENCE), evidence that implies a claim or ancestor the bundle omits (INCOMPLETE_CLOSURE), and a decision that
does not follow from the bundle (VERDICT_MISMATCH). Completeness and authenticity against the original sources require
re-fetching the pinned URLs and comparing content hashes (`verify --refetch`) or, in future, signed bundles. Refetch can
show that the evidence a bundle contains matches the public sources today; it cannot discover sources that were never
captured.

### 1.2 Verification modes (reported in `VerificationResult.modes`)
| Mode | Command | Needs | Checks |
|---|---|---|---|
| `integrity` | `python -m app.cli verify <bundle>` | bundle only | bounded reads (per-file and aggregate caps, no symlinks); typed, strict manifest containers (`MALFORMED`); file hashes, canonical evidence ids; manifest `sources` entries equal their evidence records; every evidence record's subject, `revision_sha` and source URL name the same repository and commit (and file for artifacts) |
| `recomputation` | same command | bundle only; no Relate store, no network | every license/ancestry/foundation claim re-derived from the bundled evidence (MV-007) and compared by **full canonical payload**; claim ids recomputed from payloads; parent resolutions point at revisions of the declared repository; closure completeness; the same pure evaluator recomputes every decision |
| native Relate replay | `python -m app.cli replay <bundle> --store <new.rl>` | Relate | rebuilt native graph satisfies I1–I10, Q_ANCESTRY_V1 closure/hops, identical evaluation input and decision; for replacements the transactional swap and rollback reproduce |
| `refetch` (optional, network) | `python -m app.cli verify <bundle> --refetch` | network; HF hosts and versioned arXiv only; ≤ 300 requests, byte caps | pinned files: live sha256 = recorded `content_sha256` (publisher documents: excerpt re-checked); Hub API: same commit and field value; GGUF: header re-read through the guarded bridge (≤ 4 artifacts) and canonical excerpt hash compared. Text-withheld, `org_attestation`, synthetic and missing/unavailable records are counted as `skipped`; unreachable sources as `unavailable` |
Bundles exclude license-file text (§7); engine versions 0.x are compatible only within the same minor version
(engine 0.3.0: bundles from 0.2.x report `INVALID_VERSION`).

## 2. Bundle layout
```
<bundle>/
  cert.json            manifest (below)
  evidence/            one canonical JSON file per SourceEvidence: <evidence-id>.json
  graph.json           policy-relevant subgraph: nodes + relationships (closure, claims, gaps, slot)
  policy.yaml          exact policy bytes used
  simulation.json      present only for replacement decisions
  cert.rl              OPTIONAL native Relate snapshot of graph.json for inspection (never trusted by verifier)
```

## 3. Canonicalization and hashing
- Canonical JSON: UTF-8, keys sorted, separators `,` `:` with no spaces, no NaN/Infinity; integers only in hashed
  records (sizes/counts as ints; no floats). Strings NFC-unmodified (code-point exact, as Relate stores them).
- `sha256` hex lowercase everywhere.
- Evidence file hash = sha256(canonical JSON of the evidence record). Evidence id = `ev:` + that hash.
- `evidence_set_sha256` = sha256 of the newline-joined sorted list of evidence ids.
- `bundle_sha256` = sha256(canonical JSON of `cert.json` with `bundle_sha256` field removed).

## 4. `cert.json` manifest
```json
{
  "format": "mv-cert/0.1",
  "engine": {"name": "modelveto", "version": "0.1.0", "schema_version": "mv-graph/0.1", "policy_spec": "mv-policy/0.1"},
  "parsers": {"gguf": "@huggingface/gguf@0.4.6", "card": "<name>@<version>"},
  "decision": {"id": "dec:…", "kind": "audit|simulation", "verdict": "PASS|BLOCK|UNKNOWN", "approved": false,
               "reasons": ["…reason objects per POLICY_SPEC §5…"]},
  "subject": {"application_id": "app:…|null", "slot_id": "slot:…|null", "revision_id": "hf:…@sha",
              "artifact_ids": ["art:…"]},
  "policy": {"id": "policy:strict-permissive@1", "file": "policy.yaml", "sha256": "…"},
  "sources": [{"evidence_id": "ev:…", "url": "https://huggingface.co/…/resolve/<sha>/README.md",
               "revision_sha": "…", "source_kind": "model_card", "field": "cardData.license", "sha256": "…"}],
  "gaps": [{"id": "gap:…", "kind": "unresolved_parent", "subject_id": "…"}],
  "graph": {"file": "graph.json", "sha256": "…", "node_count": 0, "relationship_count": 0},
  "rules_evaluated": ["rule:strict-permissive@1/license-allowlist", "…"],
  "queries": [{"id": "Q_ANCESTRY_V1", "sha256": "<hash of query text shipped in engine>"}],
  "simulation": {"file": "simulation.json", "sha256": "…"},
  "evidence_set_sha256": "…",
  "created_at": "2026-12-06T00:00:00Z",
  "bundle_sha256": "…"
}
```
`queries` lists the IDs/hashes of the engine's own query templates used at export time, for audit only.
**The verifier never executes query text from a bundle.**

## 5. Verification algorithm (MV-013)
1. Parse `cert.json`; reject unknown `format` major version or engine major version mismatch → `INVALID_VERSION`.
2. Recompute `bundle_sha256`, each evidence file hash, `graph.json`, `policy.yaml`, `simulation.json` hashes →
   any mismatch: `TAMPERED`.
3. Check every evidence id referenced by `graph.json` claims and by `sources` exists → else `MISSING_EVIDENCE`.
4. **Re-derive the closure from evidence**, not from stored `DERIVED_FROM` edges: rebuild AncestryClaims from
   evidence records, follow declared parents; each declared parent must be present in the bundle or covered by a
   gap → else `INCOMPLETE_CLOSURE` (catches bundles that drop a disallowed ancestor branch).
5. Rebuild the evaluation input and run the **same pure evaluator** (POLICY_SPEC §6) with the bundled policy.
6. Compare recomputed verdict + reason set with the manifest → equal: `VERIFIED`; different: `VERDICT_MISMATCH`
   (e.g. an unsupported PASS claim).
7. For simulations: recompute original-slot and candidate-slot verdicts; verify the recorded rollback check summary
   is present (rollback itself cannot be re-proven offline; the bundle records what was checked).
Output: `{status, recomputed_verdict, claimed_verdict, problems[], checked: {...counts}}`; CLI exit 0 only on `VERIFIED`.

## 6. Required adversarial tests
Modified evidence byte → TAMPERED · evidence removed → MISSING_EVIDENCE · ancestor branch removed with hashes
recomputed consistently → INCOMPLETE_CLOSURE · verdict edited PASS with hashes recomputed → VERDICT_MISMATCH ·
policy file swapped → TAMPERED (or mismatch if hash updated) · format version bumped → INVALID_VERSION ·
verifier runs with network disabled.

## 7. Restricted content
Bundles include only minimal excerpts needed for evaluation plus source URLs and hashes; never full license texts
or model weights where redistribution is not clearly permitted.
