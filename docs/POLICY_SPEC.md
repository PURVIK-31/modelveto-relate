# ModelVeto Policy Specification

Spec version: `mv-policy/0.3` · Status: **ACCEPTED** (owner-directed revisions 2026-12-06; shared contract, owner:
Claude Code). Implementation: MV-009 (`backend/app/policy/`). Decisions: D-013 (rev. 2), D-014 (rev. 2), D-022, D-028.
**0.3 (D-028, B-004):** foundation-origin evidence carries an assertion class and a binding to the exact revision;
acceptance is the general rule of §4.3; a separately named policy may accept publisher documentation.

ModelVeto evaluates an organization's **explicitly declared policy** against **available evidence**. It does not
give legal opinions. A restrictive upstream license conflicts with a strict allowlist; that is a policy conflict,
not a finding of illegality.

## 1. Verdicts
| Verdict | Meaning | Auto-approval |
|---|---|---|
| **PASS** | Every applicable check is satisfied by available evidence within the declared policy scope. | Allowed |
| **BLOCK** | A **sufficiently evidenced** violation of at least one policy rule exists (§1.1). Cites rule + evidence + path. | **Denied** |
| **UNKNOWN** | No sufficiently evidenced violation, but required evidence is missing, undeclared, inaccessible, unresolved, unsupported or contradictory, or a traversal limit was hit. | **Denied** |

**Precedence / aggregation:** `BLOCK > UNKNOWN > PASS`, applied per check → per subject → per slot → per project.
`approved = (verdict == PASS)`. Both BLOCK and UNKNOWN deny automatic approval. The result always lists *all*
reasons, so a BLOCK result also shows outstanding UNKNOWN reasons.

### 1.1 Sufficiency rules (revision 2)
1. **A sufficiently evidenced violation is BLOCK even when unrelated uncertainty exists elsewhere in the graph.**
   A missing parent on one branch never hides a proven restrictive ancestor on another.
2. **A violation is sufficiently evidenced** only when (a) the violating fact itself is uncontradicted (e.g. every
   license claim on that node is recognized and outside the allowlist, or a deny-listed license is asserted), and
   (b) the subject is reachable from the evaluated target through at least one **uncontested** ancestry path
   (§4.2, contested ancestry). Otherwise the finding is reported as UNKNOWN.
3. **Contradictory claims that prevent establishing a violation or an approval produce UNKNOWN** (license claims
   that disagree about allowed vs not allowed; a foundation-root claim on a node that also declares parents).
   Contradictions that do not affect the outcome (two different licenses that are *both* outside the allowlist)
   do not weaken a BLOCK.
4. **PASS requires all applicable checks to be satisfied.** Any unresolved required evidence yields UNKNOWN.

## 2. Evaluation scope
For a slot (or a standalone model audit) the **closure** is the target revision plus every ancestor reachable via
resolved ancestry claims (`DERIVED_FROM`) up to `max_depth`, following all relations: `finetune`, `adapter`,
`merge`, `quantized`, `unknown` (all license-relevant; `unknown` included conservatively). Multi-parent nodes
contribute every parent. Dataset licenses are **out of scope** for MVP and are never treated as model licenses (D-015).

**Artifact claims (D-022):** the target revision's license claims include the claims of the artifact(s) the slot
pins; when no artifact is pinned (standalone audit or unpinned slot), claims of *all* artifacts of the target
revision are included (conservative). Ancestor revisions contribute revision-level claims only.

## 3. Policy profile format (YAML, safe-loaded; hashed over exact bytes)
```yaml
name: strict-permissive        # policy id = policy:<name>@<version>
version: 1
description: Only selected permissive licenses anywhere in the lineage.
license_normalization: default-v1   # table in backend/app/policy/licenses.py; unknown strings stay unrecognized
rules:
  - key: license-allowlist
    kind: license_allowlist
    allow: [apache-2.0, mit, bsd-3-clause]
    deny: []                        # optional; an asserted deny-listed license is BLOCK (see 4.1)
  - key: ancestry-complete
    kind: ancestry_completeness
    accepted_foundation_sources: [org_attestation]   # FoundationClaim sources that establish a root
  - key: traversal-bounds
    kind: traversal_limits
    max_depth: 12
    max_nodes: 500
  - key: slot-fit
    kind: slot_requirements         # task / architecture / max_params / allowed_formats from DependencySlot
```
Policy files live in `data/policies/`. Validation fails closed: unknown top-level keys, unknown rule kinds,
unknown rule parameters, duplicate rule keys or kinds, a missing `traversal_limits` rule, or an unknown
normalization table → the policy is rejected (`policy_invalid`). `known_roots` from mv-policy/0.1 is removed:
foundation roots are established only by evidence (FoundationClaim), never by a bare repository list.

## 4. Rule semantics
The engine re-normalizes every license claim's `value_raw` with the policy's normalization table (claim
`value_normalized` stored in the graph is informational), so verification is reproducible from the policy alone.
For closure node `n`: `C(n)` = its license claims (§2); partition into
`A` = recognized, key ∈ allow; `N` = recognized, key ∉ allow; `U` = unrecognized, unsupported expression or
unparseable.

### 4.1 `license_allowlist` (per node, first matching row wins)
| # | Condition | Node result | Code |
|---|---|---|---|
| 1 | some recognized claim's key ∈ `deny` | BLOCK | `DENIED_LICENSE` |
| 2 | `C(n)` empty | UNKNOWN | `MISSING_LICENSE_EVIDENCE` |
| 3 | `A ≠ ∅` and `N ≠ ∅` | UNKNOWN | `CONTRADICTORY_LICENSE_EVIDENCE` |
| 4 | `U ≠ ∅` | UNKNOWN | `UNSUPPORTED_LICENSE_EXPRESSION` |
| 5 | `N ≠ ∅` (then `A = U = ∅`: every source agrees the license is outside the allowlist) | BLOCK | `LICENSE_NOT_ALLOWED` |
| 6 | otherwise (`C(n) = A`) | PASS | — |

- Row 1: a deny rule is violated by the *assertion* of a denied license by any source; other claims do not
  refute that assertion, so the violation is established (deny + allowed claim → BLOCK).
- Row 3/4 implement §1.1(3): an allowed claim or an unparseable claim beside a not-allowed claim prevents
  establishing the violation. No source is privileged: the GGUF header is not assumed truer than the card.
- Missing keys (e.g. no `general.license` in a GGUF header) create **no claim**: absence of evidence, not a
  contradiction.

### 4.2 `ancestry_completeness` (per node)
Let `P(n)` = ancestry claims with child `n`; `F(n)` = FoundationClaims on `n` **accepted** by the §4.3 rule;
`F*(n)` = FoundationClaims on `n` that assert a root (`attested_root` or `pretraining_declared`) and are bound
(`binding ≠ unbound`).
| Situation | Result | Code |
|---|---|---|
| `n` has an `unavailable_source` gap (a card / Hub metadata / config needed for ancestry could not be read) | UNKNOWN | `SOURCE_UNAVAILABLE` (**missing** ancestry evidence) |
| `P(n) = ∅`, `F(n) ≠ ∅` | PASS for this rule + INFO | `FOUNDATION_ROOT_EVIDENCED` (**evidenced root**) |
| `P(n) = ∅`, `F(n) ≠ ∅`, and a bound `derivation_declared` claim exists on `n` | UNKNOWN | `CONTRADICTORY_ANCESTRY_EVIDENCE` |
| `P(n) = ∅`, `F(n) = ∅` | UNKNOWN | `UNDECLARED_ROOT` (**undeclared**; the message lists every non-accepted foundation claim and why) |
| `P(n) ≠ ∅` and `F*(n) ≠ ∅` | UNKNOWN; outgoing edges of `n` become **contested** | `CONTRADICTORY_ANCESTRY_EVIDENCE` |
| claim in `P(n)` resolved to a revision in the closure | PASS for that claim (INFO `PARENT_REVISION_NOT_PINNED_BY_SOURCE` if `declared_repo_only`) | — |
| claim unresolved, parent repository `fetch_status` ∈ {`gated`, `private`, `error`} | UNKNOWN | `INACCESSIBLE_PARENT` (**inaccessible**) |
| claim unresolved otherwise (not found, not ingested, unpinned and unresolvable, or absent from the input) | UNKNOWN | `UNRESOLVED_PARENT` (**unresolved**) |

An evidenced foundation root is **not** automatically approved: its own license claims are still checked by 4.1,
and slot requirements by 4.4. A model with no declared parent and no accepted foundation evidence is never assumed
independent.

**Contested ancestry and BLOCK sufficiency.** Declared parents of a contested node are still traversed (conservative
superset for discovery). A BLOCK finding on node `m ≠ target` is kept only if `m` is reachable from the target
through a path with no contested edge. Otherwise it is replaced by an UNKNOWN `CONTRADICTORY_ANCESTRY_EVIDENCE`
reason on `m` whose message names the original violation (§1.1(2)).

### 4.3 Foundation-origin evidence (mv-policy/0.3, D-028)
A FoundationClaim is derived from evidence (`app.evidence.foundation`, run by the MV-007 reconciliation and by the
certificate verifier) and records **what the source asserts** and **how it is bound to the exact revision**:

| Source kind | `assertion` | `binding` |
|---|---|---|
| `org_attestation` (the organization's own registry entry; never produced by ModelVeto) | `attested_root` | `org_asserted` |
| `publisher_documentation` (publisher-authored document; verbatim excerpt + content hash) | reviewed class: `pretraining_declared` · `training_mentioned` · `derivation_declared` (anything else → `training_mentioned`; a publisher can never self-issue `attested_root`) | `exact_revision` if the document is a file of the subject repository at the subject commit (`/resolve/<sha>/…`, `revision_sha = sha`); `cited_by_exact_revision` if it is an external **versioned** document (arXiv `<id>v<N>`) whose identifier the subject's pinned model card cites (a `model_card` evidence record, field `publisher_documentation.citation`, same commit); otherwise `unbound` (revision mismatch, unversioned/unsupported locator, missing content hash, no citation) |
| any other kind | — (no claim; the root stays undeclared) | — |

**General acceptance rule** (not model-specific). A claim establishes a foundation root for node `n` iff:
(a) its source is in the policy's `accepted_foundation_sources`; (b) `binding ≠ unbound` (bound to `n` exactly);
(c) `org_attestation` asserts `attested_root`, or `publisher_documentation` asserts a class listed in the policy's
`accepted_publisher_assertions` (default `[pretraining_declared]` when `publisher_documentation` is accepted); and
(d) nothing contradicts it: no declared parent of `n` (§4.2 contested) and no bound `derivation_declared` claim.

Policy validation fails closed: only `org_attestation` and `publisher_documentation` may appear in
`accepted_foundation_sources`; `accepted_publisher_assertions` must be a non-empty subset of
{`pretraining_declared`, `training_mentioned`} and requires `publisher_documentation`.

**Registry-scoped organization attestations (additive, D-035, 2026-12-06).** An `ancestry_completeness` rule may name
`organization_registry: <id>` (requires `org_attestation` in `accepted_foundation_sources`; id `[a-z0-9][a-z0-9-]{0,62}`).
Attestations generated from an organization registry file (`data/org-registries/<id>.yaml`, format
`mv-org-registry/1`, `app.evidence.org_registry`) carry the tag `[org-registry:<id>]` (plus `; ILLUSTRATIVE` for
fictional registries) at the start of their basis. Acceptance condition (c) for `org_attestation` becomes: the claim's
registry tag equals the rule's `organization_registry` (untagged claims ⇔ a rule naming no registry). Hence
registry-free policies (strict-permissive, publisher-documented-origin) never accept a registry attestation, and a
registry policy never accepts another registry's or an untagged attestation. Registry data is never committed to a
store: it is written only inside a native rollback-only transaction while the naming policy is evaluated
(`app.policy.overlay`); a policy whose registry file is missing is not selectable. The INFO reason says
`ILLUSTRATIVE organization registry '<id>' … not a genuine independent attestation` when the accepted root came from an
illustrative registry. An organizational approval is a governance decision, never evidence of training provenance;
it never overrides the license rule.

Shipped profiles: `policy:strict-permissive@1` accepts `org_attestation` only (unchanged);
`policy:publisher-documented-origin@1` additionally accepts bound `pretraining_declared` publisher documentation;
`policy:acme-illustrative-strict@1` (ILLUSTRATIVE example) = strict-permissive rules with `organization_registry:
acme-illustrative`, a fictional organization registry.
**Publisher documentation is publisher-declared evidence, not an independent guarantee of training provenance**; the
INFO reason says so whenever it is what established a root. BLOCK and UNKNOWN both deny automatic approval.

### 4.4 `traversal_limits`
- A node at depth `max_depth` with resolved parents, or a node left unexpanded because `max_nodes` closure nodes
  were reached → **UNKNOWN** `TRAVERSAL_LIMIT` (subject = frontier node).
- A cycle among resolved ancestry edges within the closure → **UNKNOWN** `CYCLE_DETECTED` (subject = smallest id
  on the cycle; path = the cycle). Traversal never loops.

### 4.5 `slot_requirements` (only when a slot is evaluated and the policy has this rule)
For each requirement declared on the slot, checked on the target revision (format: on the slot's artifacts, §2):
| Requirement | Evidence field | Evidence satisfies | Evidence violates | Evidence missing / conflicting |
|---|---|---|---|---|
| `task` | revision `pipeline_tag` | PASS | BLOCK `SLOT_REQUIREMENT_VIOLATED` | UNKNOWN `MISSING_SLOT_METADATA` |
| `allowed_architectures` | revision `architecture` | PASS | BLOCK | UNKNOWN |
| `max_params` | revision `param_count` (+ `param_count_source`) | PASS | BLOCK | UNKNOWN |
| `allowed_formats` | artifact `format` (pinned artifact; else all artifacts) | PASS (all in scope allowed) | BLOCK (none allowed) | UNKNOWN (no artifacts, or mixed when unpinned) |
Conflicting parameter-count sources are recorded by reconciliation as a `missing_slot_metadata` gap with
`param_count` unset → UNKNOWN.

## 5. Reason codes (stable; API/UI/certificates depend on them)
BLOCK: `DENIED_LICENSE`, `LICENSE_NOT_ALLOWED`, `SLOT_REQUIREMENT_VIOLATED`.
UNKNOWN: `MISSING_LICENSE_EVIDENCE`, `UNSUPPORTED_LICENSE_EXPRESSION`, `CONTRADICTORY_LICENSE_EVIDENCE`,
`CONTRADICTORY_ANCESTRY_EVIDENCE`, `UNRESOLVED_PARENT`, `INACCESSIBLE_PARENT`, `UNDECLARED_ROOT`,
`TRAVERSAL_LIMIT`, `CYCLE_DETECTED`, `MISSING_SLOT_METADATA`, `SOURCE_UNAVAILABLE`.
INFO (never changes verdict): `FOUNDATION_ROOT_EVIDENCED`, `PARENT_REVISION_NOT_PINNED_BY_SOURCE`,
`ARTIFACT_HEADER_NOT_INSPECTED`.
Each reason carries: `code`, `severity` (BLOCK|UNKNOWN|INFO), `rule_id`, `subject_id`, `evidence_ids`, `gap_ids`,
`path` (list of revision ids from target to subject), `message` (human text generated from a template, never an LLM).

## 6. Determinism requirements
- Same evaluation input + same policy bytes + same engine version ⇒ byte-identical result JSON (reasons sorted by
  severity rank BLOCK < UNKNOWN < INFO, then code, subject_id, rule_id, message).
- No wall-clock, randomness, network or LLM inside evaluation. Timestamps are added outside the hashed core.
- Path choice is deterministic: breadth-first, parents visited in sorted id order, uncontested paths preferred.
- The evaluator is a pure function over an **evaluation input** (closure revisions, artifacts, repositories,
  claims, gaps, slot, policy). The same function is used by the API, CLI, MCP and the offline certificate verifier.

## 7. Required test cases (expected outcomes specified before implementation)
Implemented in `backend/tests/policy/test_engine_cases.py` (pure) and `backend/tests/graph/test_vertical_slice.py`
(through Relate):
evidenced foundation root with allowed license → PASS · evidenced root with restrictive license → BLOCK ·
undeclared root → UNKNOWN `UNDECLARED_ROOT` · foundation claim from a non-accepted source → UNKNOWN
`UNDECLARED_ROOT` · ancestry source unavailable → UNKNOWN `SOURCE_UNAVAILABLE` · 2-hop restrictive ancestor under
permissive-labeled child → BLOCK citing the ancestor path · multi-parent merge with one restrictive parent → BLOCK ·
multi-parent with one unresolved parent and rest allowed → UNKNOWN `UNRESOLVED_PARENT` · gated parent → UNKNOWN
`INACCESSIBLE_PARENT` · restrictive parent plus unresolved sibling parent → BLOCK (with the UNKNOWN reason also
listed) · contradictory card vs header on same node → UNKNOWN · two different not-allowed licenses → BLOCK ·
not-allowed plus unrecognized claim → UNKNOWN · missing GGUF license key + card allowed → PASS for that node ·
unsupported expression (`apache-2.0 OR other`) → UNKNOWN · deny-listed claim plus allowed claim → BLOCK ·
foundation claim on a node that declares parents → UNKNOWN `CONTRADICTORY_ANCESTRY_EVIDENCE` · restrictive
ancestor reachable only through contested ancestry → UNKNOWN (not BLOCK) · cycle → UNKNOWN · depth limit → UNKNOWN ·
depth limit plus proven violation within bounds → BLOCK · slot max_params exceeded → BLOCK · slot param count
missing → UNKNOWN · project aggregation of (PASS, UNKNOWN, BLOCK) → BLOCK · different revisions of the same repo
evaluated independently · BLOCK and UNKNOWN both `approved = false`.
