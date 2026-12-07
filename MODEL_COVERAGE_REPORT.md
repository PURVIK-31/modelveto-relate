# ModelVeto — Model Coverage and Replacement Intelligence Report

Branch `agent/claude-model-coverage` (from `main` `bbc9b16`) · 2026-12-06 · Claude Code (coordinator), with research
subagents (Sonnet ×3, Haiku ×1) whose every proposal was re-read against the pinned source text by the coordinator and
re-verified verbatim by the capture tool. **Pending owner manual validation (B-009 / MV-021).**

ModelVeto evaluates explicit policy against available evidence. Nothing here is legal advice, authenticated training
provenance, or a functional-equivalence guarantee. Publisher-declared pretraining is publisher-declared evidence, not
proof of training from scratch. All figures below are measured outputs of committed tools on committed data.

## 0. Final evidence review before integration (2026-12-06, coordinator) — supersedes the figures below where they differ

Method: every one of the 23 new pinned `README.md` documents was re-fetched at its commit (23/23 content sha256 equal
the committed records; 23/23 ungated; Hub `cardData.base_model` empty for all 23) and read in full against the
`pretraining_declared` class (named model **plus** a token budget or data mixture for its pretraining run), searching for
contradicting ancestry (fine-tuned / converted / update over / initialized / distilled / based on). Records were then
regenerated offline from those verified bytes with the unchanged capture tool (the 16 unchanged declarations reproduce
byte-identical record ids), and the canonical store was rebuilt offline (pipeline first proven byte-identical on the
pre-review inputs: snapshot bytes equal, logical `22266d6e…`).

| Declaration | Outcome | Reason (from the pinned card) |
|---|---|---|
| Qwen/Qwen2.5-0.5B · 1.5B · 3B · 7B | **reclassified `training_mentioned`** (kept as evidence, not accepted) | Card says "This repo contains the base N Qwen2.5 model … Training Stage: Pretraining" only: no token budget, no data mixture; the Qwen2.5 report is not cited by the card |
| mistralai/Mistral-7B-v0.1 | **reclassified `training_mentioned`** | "a pretrained generative text model" / "a pretrained base model" describes the model type; no budget, mixture or run description; paper cited unversioned |
| microsoft/Phi-3.5-mini-instruct | **withdrawn** (`rejected.yaml`) | Release Notes: "This is an update over the June 2024 instruction-tuned Phi-3 Mini release … used additional post-training data" — an undeclared predecessor in another repository |
| microsoft/Phi-3-mini-4k-instruct | **withdrawn** | Release Notes: "an update over the original instruction-tuned Phi-3-mini release" with "additional post-training data", previous version at commit `ff07dc01…`; revision-exact root is ambiguous, so not auto-approved |
| Qwen3-{0.6B,1.7B,4B,8B}-Base | accepted | Named model, "Training Stage: Pretraining", "pre-trained on 36 trillion tokens" (family-level figure on each card) |
| SmolLM2-1.7B · SmolLM-135M · SmolLM-360M | accepted | Token budgets (11T / 600B); SmolLM cards: transformers conversion of the publisher's own nanotron checkpoint; "advances over its predecessor SmolLM1" is a capability comparison |
| microsoft/phi-2 | accepted | 1.4T training tokens + data mixture; training data includes GPT-3.5-generated synthetic text (data provenance is out of scope, D-015) |
| TinyLlama-1.1B-…-3T | accepted | Pretraining on 3T tokens; adopts Llama 2 architecture **and tokenizer** (no weights stated) — tokenizer provenance is not modelled |
| OLMo-2-0425-1B | accepted | OLMo-mix-1124 + 4T tokens; card states the 1B model was not merged |
| Pythia-160m/410m/1b · GPT-Neo-125m/1.3B · GPT-J-6B | accepted | Model-named Pile training + token counts |

No accepted declaration claims training from scratch; every reason text keeps "publisher-declared origin, not an
independent guarantee of training provenance". Redistribution: only short verbatim excerpts, URLs and content hashes are
stored (no card bodies, no license texts); all 23 repositories were public and ungated.

**Recomputed distributions (canonical store, 253 revisions, every revision evaluated):**

| Policy | PASS | BLOCK | UNKNOWN |
|---|---|---|---|
| `strict-permissive@1` | 0 | 66 | 187 |
| `publisher-documented-origin@1` | **41** (was reported 80) | 66 | 146 |

Distinct accepted roots with PASS: 18 (SmolLM2 ×3, SmolLM ×2, Qwen3 ×4, phi-2, TinyLlama, OLMo 2, Pythia ×3, GPT-Neo ×2,
GPT-J); 9 families; GGUF PASS revisions: 10. New logical snapshot `f3f5580d016b7f87a0bfba17ff57eca9b866a1455aeacebdd0443a349c25af39`,
evidence 6,027, foundation claims 25 (5 of them `training_mentioned`, not accepted).

Against the frozen MVP corpus (196 shared revisions): strict-permissive BLOCK→BLOCK 66, UNKNOWN→UNKNOWN 130; publisher
BLOCK→BLOCK 66, PASS→PASS 6, UNKNOWN→PASS 1, UNKNOWN→UNKNOWN 123. **Independently reviewed expected outcomes** (written
from this review before running, encoded in `tests/realdata/test_model_coverage.py` and
`test_policy_isolation_review.py`): the 7 downgraded roots are UNKNOWN `UNDECLARED_ROOT`; the 18 accepted roots PASS; no
PASS closure contains a downgraded root and every PASS closure contains an accepted root; strict-permissive has no PASS;
Codex's 5 subject-pinned prelabels keep their expected verdicts (2 of them now report a different gap code because the
full store resolves parents that their targeted fixtures omitted; still UNKNOWN). 0 failures.

**Replacement scenarios after the review** (rank 1 of the live search, never hardcoded; certificates regenerated, all
VERIFIED + REPRODUCED): demo-local-assistant BLOCK→PASS SmolLM2-1.7B-Instruct-GGUF (SmolLM2-135M still PASS at rank 4;
the original MVP certificate is unchanged) · edge-summarizer BLOCK→PASS Qwen3-1.7B-GGUF · research-notebook UNKNOWN→PASS
Qwen3-4B-GGUF · support-server BLOCK→PASS Qwen3-4B-Base · workstation-copilot BLOCK→PASS Qwen3-8B-GGUF · visual-qa: no
compliant replacement. The illustrative ACME registry (an organizational decision, independent of publisher documents)
still approves Qwen2.5 and Phi-3.5 roots; its results remain disclosed as ILLUSTRATIVE and separate.

**Policy isolation (independent tests, real store copy, public-mode API):** canonical `.rl` bytes and logical snapshot
unchanged after ACME audit/project/find/simulate/lineage/export; no committed `org_attestation` evidence; genuine
policies' results identical before/after ACME use, and verdicts + reason codes identical even with ACME attestations
physically present (only UNDECLARED_ROOT messages add "not accepted by this policy"); ACME unselectable without its
registry file and never a default; extra request fields / policy paths / registry ids rejected (422/404); every ACME
accepted root and certificate carries ILLUSTRATIVE; simulate rollback before == after ≠ during. Docker/Render ship the
registry file, which makes the opt-in ACME policy *selectable*; it cannot change the genuine policies (single worker
thread, rollback-only overlay, tag-scoped acceptance).

## 1. Summary

| Metric (identical policies) | Original DB (`bbc9b16`) | Expanded DB |
|---|---|---|
| Model revisions | 196 | **253** |
| Artifacts (inspected GGUF headers) | 18 | **39** |
| Evidence records | 4,534 | **6,029** |
| Foundation claims (reviewed declarations) | 4 (2 roots) | **27 (25 roots)** |
| Resolved ancestry relationships (`DERIVED_FROM`) | 216 | **292** |
| Ancestry claims / license claims / gaps | 364 / 348 / 141 | 438 / 470 / 164 |
| `publisher-documented-origin@1` PASS revisions | 6 | **80** |
| — of which with a GGUF artifact | 2 | **22** |
| Distinct PASS foundation roots | 2 | **24** |
| Distinct PASS model families / publishers | 1 / 1 (SmolLM2, HuggingFaceTB) | **11 / 7** (Qwen2.5, Qwen3 · SmolLM, SmolLM2 · Phi · Mistral · TinyLlama · OLMo 2 · Pythia, GPT-Neo, GPT-J; publishers Qwen, HuggingFaceTB, Microsoft, Mistral AI, TinyLlama, AllenAI, EleutherAI) |
| `strict-permissive@1` PASS | 0 | 0 (unchanged by design: no real organization attestations) |
| Applications (6 illustrative) with an approved, same-size-class replacement (publisher policy) | 0 of 5 present | **5 of 6** |
| False-approval regressions (196 shared revisions) | — | **0** |

Logical snapshot: `1e06fbb3…` → `22266d6e4905873e54a8a8b30af5e0b159e38f206c2e9aa12e678666eb91510b`
(`data/modelveto.manifest.json`), rebuilt offline from
`data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json` (sha256 `3080c861…`). Invariants I1–I10: 0 violations.

## 2. Verdicts by policy (every revision in each store; no sampling)

| Policy | Store | PASS | BLOCK | UNKNOWN |
|---|---|---|---|---|
| `policy:strict-permissive@1` | original (196) | 0 | 66 | 130 |
| | expanded (253) | 0 | 66 | 187 |
| `policy:publisher-documented-origin@1` | original (196) | 6 | 66 | 124 |
| | expanded (253) | **80** | 66 | 107 |
| `policy:acme-illustrative-strict@1` (**ILLUSTRATIVE**, reported separately, never mixed) | expanded | see §6 | | |

Transitions on the 196 revisions present in both stores: strict-permissive `BLOCK→BLOCK 66, UNKNOWN→UNKNOWN 130`
(byte-identical results, tested); publisher policy `BLOCK→BLOCK 66, PASS→PASS 6, UNKNOWN→PASS 29, UNKNOWN→UNKNOWN 95`.
No BLOCK changed; every new PASS has an accepted, reviewed foundation root in its closure (`false_approval_flags: []`).

PASS by parameter budget (publisher policy): original `≤0.5B 6` → expanded `≤0.5B 20 · 0.5–2B 36 · 2–4B 5 · 4–8B 12 ·
>8B 3 · unknown 4`.

Remaining UNKNOWN reason codes (publisher policy, revisions affected; a revision can have several):
`UNDECLARED_ROOT 90 (was 115) · UNRESOLVED_PARENT 56 (60) · MISSING_LICENSE_EVIDENCE 28 (28) · INACCESSIBLE_PARENT 21 (17)
· UNSUPPORTED_LICENSE_EXPRESSION 11 (7) · CONTRADICTORY_LICENSE_EVIDENCE 1 (1)`.

Mean single-revision audit latency (Windows laptop, warm, includes the Relate closure query): 2.6–3.7 ms.

## 3. Verified foundation families (publisher-documented-origin)

Registry: `data/evidence/publisher-origin/declarations.yaml` (25 roots; 23 new). Records:
`records-2026-12-06.json` (SmolLM2, earlier) and `records-2026-12-06-coverage.json` (23 records, 46 bounded requests,
205 KB, every excerpt re-found verbatim in the document fetched at the pinned commit; content sha256 recorded). Every
document is the subject repository's own `README.md` at the subject commit (`binding: exact_revision`); SmolLM2 also
binds a cited, versioned arXiv report.

| Root (exact revision) | License | Basis (verbatim excerpts in the registry) | Caveat recorded |
|---|---|---|---|
| Qwen/Qwen2.5-0.5B@060db649… · 1.5B@8faed761… · 7B@d1497293… | apache-2.0 | "This repo contains the base N Qwen2.5 model … Training Stage: Pretraining" | no per-model token budget; Qwen2.5 report not cited by the card |
| Qwen/Qwen2.5-3B@3aab1f19… | **other** | same | declared root, but license unrecognized → never PASS |
| Qwen/Qwen3-{0.6B,1.7B,4B,8B}-Base | apache-2.0 | "Training Stage: Pretraining"; "pre-trained on 36 trillion tokens" | token count stated for the family |
| microsoft/phi-2@810d3678… | mit | "Training tokens: 1.4T tokens"; dataset size + mixture | — |
| microsoft/Phi-3-mini-4k-instruct@f39ac1d2… · Phi-3.5-mini-instruct@2fe19245… | mit | "Training data: 4.9T / 3.4T tokens" | instruct-only release (includes publisher post-training) |
| TinyLlama/TinyLlama-1.1B-intermediate-step-1431k-3T@59f6f375… | apache-2.0 | "aims to pretrain a 1.1B Llama model on 3 trillion tokens"; its "Pretrain Tokens 3T" row | adopts Llama 2 architecture/tokenizer (no weights stated) |
| mistralai/Mistral-7B-v0.1@27d67f1b… | apache-2.0 | "is a pretrained generative text model with 7 billion parameters" | weakest accepted: no token budget |
| HuggingFaceTB/SmolLM2-1.7B@effd688a… (+ 135M/360M from MVP) | apache-2.0 | "trained on 11 trillion tokens …" | — |
| HuggingFaceTB/SmolLM-135M@1d461723… · 360M@59f7ef24… | apache-2.0 | "Pretraining tokens: 600B" | transformers conversion of the publisher's own nanotron checkpoint |
| allenai/OLMo-2-0425-1B@a1847dff… | apache-2.0 | "pre-trained on OLMo-mix-1124"; "OLMo 2-1B … 4 Trillion" | — |
| EleutherAI/pythia-{160m,410m,1b} · gpt-neo-{125m,1.3B} · gpt-j-6b | apache-2.0 / mit | model-named Pile training + token budgets | Pythia token sentence is suite-wide |

Full revisions, URLs, excerpts and `review_note`s: the registry file. PASS revisions per root and their metadata:
`data/evaluation/model-coverage-2026-12-06/comparison.json` (`new_pass_revisions`).

## 4. Rejected foundation declarations (`data/evidence/publisher-origin/rejected.yaml`)

| Candidate | Why it stays UNKNOWN |
|---|---|
| TinyLlama-1.1B-Chat-v1.0 | card: "finetuned on top of TinyLlama…-3T" (derivation) but no `base_model`, so no edge to traverse |
| Mistral-7B-Instruct-v0.2 | instruct fine-tune of Mistral-7B-v0.2, no `base_model`, no pretraining statement |
| microsoft/Phi-3-mini-4k-instruct-gguf | publisher GGUF conversion without `base_model`; a conversion is not a pretraining run |
| allenai/OLMo-1B-hf | "converted from allenai/OLMo-1B" — another repository, undeclared |
| OLMo-2-1124-7B chain | SFT declares parent `allenai/OLMo2-7B-1124`, a renamed repo; the redirect is refused (`INACCESSIBLE_PARENT`) |
| Qwen2.5 arXiv:2412.15115 / Qwen3 arXiv:2505.09388 | not cited by the pinned card / cited only in BibTeX → not bindable; cards used alone |
| Qwen2.5-3B (+Instruct, GGUF), TheBloke/phi-2-GGUF | license `other` → `UNSUPPORTED_LICENSE_EXPRESSION` |

Nothing was inferred from a missing `base_model`, an organization name, a license tag, or a quantizer's description.

## 5. Real replacement scenarios (`data/manifests/*.yaml`, illustrative wiring over real evidence)

Runner: `python -m app.simulation.scenarios`. The candidate is **never hardcoded**: it is rank 1 of `find_candidates`
when that is PASS. Each success: audit original → conflict → candidates → candidate's full declared ancestry → slot
requirements → native Relate transaction → evaluate → roll back → logical before == after ≠ during → certificate →
offline verification → native replay. Results: `data/evaluation/model-coverage-2026-12-06/scenarios-real.json`.

| Application (requirements) | Original (real) | Conflict | publisher-documented-origin | Certificate |
|---|---|---|---|---|
| demo-local-assistant (llama, ≤2B, GGUF) | Doey V1 Q8_0 GGUF (1.24B) | `LICENSE_NOT_ALLOWED` llama3.2 | BLOCK → **PASS** SmolLM2-1.7B-Instruct-GGUF (root SmolLM2-1.7B) | VERIFIED + replay, `47d34222…` |
| edge-summarizer (6 archs, ≤3B, GGUF) | gemma-2-2b-it GGUF (2.61B) | Gemma terms | BLOCK → **PASS** Qwen2.5-1.5B-Instruct-GGUF | VERIFIED + replay, `e8c7d26e…` |
| research-notebook (≤4.1B, GGUF) | Qwen2.5-3B-Instruct GGUF (3.40B) | license `other` (UNKNOWN) | UNKNOWN → **PASS** Phi-3.5-mini-instruct GGUF (3.82B) | VERIFIED + replay, `eb594fe5…` |
| workstation-copilot (≤9B, GGUF) | Meta-Llama-3.1-8B-Instruct GGUF | llama3.1 | BLOCK → **PASS** Qwen3-8B-GGUF (root Qwen3-8B-Base) | VERIFIED + replay, `c2ded7bc…` |
| support-server (≤7.5B, any format) | Llama-3.1-Tulu-3-8B-SFT | llama3.1 + 8.03B > budget | BLOCK → **PASS** OpenHermes-2.5-Mistral-7B (root Mistral-7B-v0.1) | VERIFIED + replay + **live refetch 66/66 matched**, `dd0531c7…` |
| visual-qa (image-text-to-text, ≤13B) | gemma-3-12b-it | Gemma terms + unresolved parent | **No compliant replacement found under this policy.** Closest: Idefics3-8B (`missing_foundation_evidence`), text-generation GGUFs lacking a Hub task (`missing_requirement_metadata`) | — |

Under `strict-permissive@1` every scenario reports "No compliant replacement found under this policy." with the closest
candidates labelled `missing_foundation_evidence` (no organization attestations exist in real data). The original
MVP certificates (`data/certificates/real/audit-doey-…`, `simulate-doey-to-smollm2-135m-…`) remain committed and VERIFIED.

**Usefulness, measured with identical policies and requirements** (`comparison.json`): on the original DB the publisher
policy also "approved" a replacement for 4 of 5 present applications, but always SmolLM2-135M/360M (e.g. a 135M model
for an 8B copilot). Same-size-class replacements (candidate ≥ 50% of the original's parameters — a metric defined after
the first comparison run, disclosed as post-hoc): **0 of 4 → 5 of 5** (visual-qa has none in either). Replacement
roots: 2 SmolLM2 roots → SmolLM2-1.7B, Qwen2.5-1.5B, Qwen3-8B-Base, Phi-3.5-mini, Mistral-7B-v0.1.
Latency (mean, this run): find candidates 236 → 452 ms (the search now evaluates every structurally fitting revision
instead of pre-filtering, and the store is larger); simulate 541 → 753 ms. Run-to-run variance on this laptop is up to
~3×; numbers are indicative.

Dataset terms are out of scope (D-015): zephyr-7b-beta and OpenHermes-2.5 PASS on model licenses and declared ancestry;
their training data (model-generated chat data) is not evaluated. Compatibility is metadata fit only.

## 6. Illustrative organization registry (separate, opt-in; D-035)

- `data/org-registries/acme-illustrative.yaml` — **fictional** ACME Corp; 7 exact-revision entries (Qwen2.5-0.5B/1.5B,
  SmolLM2-135M/360M/1.7B, Phi-3.5-mini, OLMo-2-1B; deliberately *not* Mistral or Qwen3, showing organizational
  judgement); explains who would authorize entries in a real deployment.
- `policy:acme-illustrative-strict@1` = strict-permissive rules + `organization_registry: acme-illustrative`.
- Isolation by construction: registry evidence is never in any committed snapshot or store; it is written only inside a
  native rollback-only transaction while that policy is evaluated (`app/policy/overlay.py`). The engine accepts a
  registry-tagged attestation only under the policy naming that registry; the genuine policies reject it even if
  present. Tested: strict-permissive results on all 253 revisions are byte-identical before/after ACME evaluations, and
  the logical snapshot is unchanged.
- Disclosure: INFO reason "ILLUSTRATIVE organization registry 'acme-illustrative': a fictional example approval, not a
  genuine independent attestation"; evidence text `[org-registry:acme-illustrative; ILLUSTRATIVE]`; CLI banner; MCP
  server instructions; `GET /api/policies` → `organization_registry.illustrative: true`; UI banner and labels;
  certificate evidence (`data/certificates/illustrative/`, VERIFIED + replay).
- ACME scenarios (`scenarios-illustrative-acme.json`, never mixed with real statistics): 5 of 6 BLOCK/UNKNOWN → PASS
  (workstation-copilot and support-server pick Qwen2.5-1.5B / Phi-3.5 because ACME never approved Qwen3 or Mistral);
  visual-qa none.

## 7. Engineering changes

Backend: registry-scoped org attestations (`app/evidence/org_registry.py`, `app/policy/overlay.py`, engine acceptance
and disclosure, policy `organization_registry` parameter, registry-aware simulation in three rolled-back transactions);
candidate search without a metadata pre-filter, with `status`, `failed_constraints`, size/architecture/task and
footprint ranking (`app/simulation/replace.py`); scenario runner, coverage measurement and before/after comparison
(`app/simulation/scenarios.py`, `app/evidence/coverage.py`, `app/evidence/compare.py`); `corpus.add_pack` adds
artifacts inspected on an identical existing revision; publisher capture `--max-requests` (1..200, explicit).
Frontend: grouped candidates (approved / requires review / rejected), exact no-compliant state with closest candidates
and a diagnosis, policy comparison derived from each policy's rule, missing-foundation-evidence explanations, publisher
vs organization vs ILLUSTRATIVE labels, persistent illustrative banner, status/architecture/budget filters, new live
presets, landing figures 253 / 6,029. Deployment config (not deployed): all six manifests and `data/org-registries` in
the image / Render blueprint.

Security controls unchanged: registered exact-id policy selection (a registry policy is unselectable without its
registry file), rate/size/concurrency/certificate limits, source-fetch allowlist and byte caps, fail-closed policy
parsing (new parameter validated), graph invariants, certificate verification. No downloaded code executed; no
`trust_remote_code`; no weights downloaded (GGUF headers only, HTTP 206 range reads).

## 8. Tests (actual results, this branch, Windows)

| Suite | Command | Result |
|---|---|---|
| Backend | `cd backend && uv run pytest -q` | **306 passed, 1 skipped** (symlink permission), 2 network deselected |
| Backend lint | `uv run ruff check .` | All checks passed |
| Node GGUF reader | `cd tools/gguf-reader && node --test` | **17 passed** |
| Frontend lint / unit / build | `npm run lint` / `npm test` / `npm run build` | clean / **26 passed** / OK |
| Browser WASM | `npm run test:browser` | PASS |
| Canonical real-data E2E | `npm run test:e2e` (live FastAPI public mode + Vite + Chromium) | PASS |
| Offline clean checkout | fresh `git clone` of the branch | see §8.1 |

New tests: `tests/evidence/test_org_registry.py`, `tests/policy/test_org_registry_policy.py`,
`tests/graph/test_org_overlay.py`, `tests/realdata/test_model_coverage.py`, REST illustrative-policy test, updated
candidate-ranking tests (expectations written before running), `ReplacementPanels.test.tsx` (no-compliant state,
UNKNOWN labelling, illustrative banner, filters, evidence labels, rule-not-name policy comparison). Existing coverage
of weak/ambiguous claims, revision mismatches, contradictions, unsupported sources, multi-parent and inaccessible
parents remains in `test_foundation_binding.py`, `test_foundation_policy.py` and `test_engine_cases.py`.

### 8.1 Reproduction results (fresh clone of commit `8d0b5ed`)
- Offline rebuild from the committed snapshot → logical `22266d6e…`, identical to the committed `data/modelveto.rl`.
- Backend `pytest` 306 passed / 1 skipped; ruff clean; frontend lint clean, 26 tests passed, build OK.
- `cli verify` on all 8 committed certificates: 8 × VERIFIED; `cli replay` on the 6 new ones: 6 × REPRODUCED.
- Live refetch (`verify --refetch`, support-server bundle): VERIFIED, 66 checked / 66 matched, 17 requests.
- Scenario certificates are byte-reproducible: regenerating them gave identical `bundle_sha256` values.
- The original DB rebuilt from `git show bbc9b16:…` gives the MVP logical snapshot `1e06fbb3…`.

## 9. Repository size

Tracked bytes at `bbc9b16`: 21,278,961. Changes: canonical snapshot 3,098,293 → 4,121,101 (old file removed; in git
history/tag `v0.1.0-mvp`); `data/modelveto.rl` 10,313,728 → 13,733,888; +5 real scenario certificates (~3.4 MB) +1
illustrative (~0.85 MB); capture summary 105 KB; publisher records ~40 KB. The raw capture pack (1.4 MB) and HTTP
caches are not committed. Tracked bytes after: 27,121,601 (+5.84 MB) at `8d0b5ed`.

## 10. Remaining evidence gaps and known limitations

- 107 publisher-policy UNKNOWN revisions remain, chiefly community fine-tunes/quantizations of Llama/Gemma/DeepSeek
  families with undeclared roots or unresolved parents; Gemma- and Llama-licensed lineages are BLOCK by policy.
- Declarations are publisher statements read by an agent; owner validation is pending (B-009). Qwen2.5 and Mistral
  declarations carry no per-model token budget.
- Ranking heuristic (closest footprint) is deterministic but not a quality measure; compatibility ≠ functional
  equivalence. Dataset terms are not evaluated (D-015).
- The targeted corpus (253 revisions) is not representative of Hugging Face; counts describe this corpus only.
- Mobile REPLACE tables scroll horizontally; on a 390 px screen the verdict badge can be clipped inside the table
  (no page-level sideways scroll).
- Hosted deployment is unchanged (not redeployed); the frozen v0.1.0-mvp benchmark is untouched
  (`tests/evaluation/results/v0.1.0-mvp/`).

## 11. Reproduction

```
cd backend && uv sync
uv run python -m app.evidence.corpus --store ../.tmp/r.rl --force \
  --evidence-snapshot ../data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json
uv run python -m app.graph.snapshot ../.tmp/r.rl            # 22266d6e4905873e…
uv run python -m app.evidence.coverage --store ../data/modelveto.rl --policy strict-permissive \
  --policy publisher-documented-origin
uv run python -m app.simulation.scenarios --store ../data/modelveto.rl --manifests ../data/manifests \
  --policy strict-permissive --policy publisher-documented-origin
git show bbc9b16:data/evidence/canonical/modelveto-evidence-2026-12-06.json > ../.tmp/old.json
uv run python -m app.evidence.corpus --store ../.tmp/old.rl --force --evidence-snapshot ../.tmp/old.json  # 1e06fbb3…
uv run python -m app.evidence.compare --old ../.tmp/old.rl --new ../data/modelveto.rl --manifests ../data/manifests \
  --policy strict-permissive --policy publisher-documented-origin --out ../.tmp/cmp.json
uv run python -m app.cli verify ../data/certificates/real/scenarios/<bundle>          # offline
uv run python -m app.cli replay ../data/certificates/real/scenarios/<bundle> --store ../.tmp/replay.rl
uv run python -m app.cli audit hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c \
  --store ../data/modelveto.rl --policy acme-illustrative-strict      # ILLUSTRATIVE banner; canonical store untouched
```
Network (optional): re-capture with `app.ingestion.feasibility` using `data/evidence/model-coverage-2026-12-06.json`
(`--replay`) and `app.evidence.publisher --max-requests 60`.

## 12. Recommended deployment steps (require owner approval)

1. Owner reviews the 23 new declarations and the rejections (B-009/MV-021), and decisions D-035/D-036.
2. Merge `agent/claude-model-coverage` into `main` (coordinator, with approval); rerun the full suites on `main`.
3. Rebuild/redeploy the Render API image (it now ships six manifests and `data/org-registries`); run
   `scripts/check_deployment.py --hosted`; redeploy Vercel (new UI, regenerated `storeRepos.ts`).
4. Decide whether the hosted demo should list the illustrative ACME policy (it is labelled everywhere; removing
   `data/org-registries` from the image makes it unselectable).
