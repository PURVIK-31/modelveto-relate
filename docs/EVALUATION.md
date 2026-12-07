# Evaluation (MV-020)

Status: **Frozen MVP evaluated.** All 37 prelabels were exercised. Two counterbalanced pairs of independent coding-agent sessions ran on one pinned task. Human adjudication and broader trials remain pending. [Release results](#8-frozen-v010-mvp-evaluation)

## 1. Compared approaches (same pinned evidence snapshot, same policy)
1. **Model-card-only inspection** uses the exact target README's front-matter license with the same license allowlist and recognition table as ModelVeto. A recognized allowed label yields PASS, a recognized disallowed label yields BLOCK, and a missing or unsupported value yields UNKNOWN. The baseline receives no parent declarations, header evidence, attestations or slot requirements. Report its apparent approvals against the independent full-policy labels to expose false PASS cases.
2. **Ancestry-aware scanning** uses `amagi-weights` on the overlapping tasks of lineage and license inconsistency detection. Its documented CLI includes `--json`, `--depth`, `--no-lineage` and `--offline`. Its commercial-use decision answers a different question from the project allowlist, so capture it separately and compare the observed parents, coverage and license findings. [Scanner CLI and output documentation](https://pypi.org/project/amagi-weights/)
3. **ModelVeto full workflow** — multi-source evidence, closure traversal, three-valued policy, replacement, replay.

## 2. Ground truth
- Expected outcomes are **specified independently before running** ModelVeto: a human-reviewed label per case
  (`expected_verdict`, `expected_reason_codes`, `expected_closure`), stored in `tests/evaluation/cases/*.yaml`
  with the reviewer and date.
- Real cases (pinned public evidence) and synthetic fixtures are kept in separate suites and reported separately.

## 3. Metrics (reported separately, with denominators)
| Metric | Definition |
|---|---|
| Verdict accuracy | correct PASS/BLOCK/UNKNOWN vs labels; confusion matrix |
| False PASS count | cases labeled BLOCK/UNKNOWN that a method approves (the critical safety metric) |
| Missing-evidence handling | % of cases with known gaps reported as UNKNOWN with the right gap kind |
| Multi-hop correctness | closure set equality vs labeled ancestry (≥ 2 hops) |
| Multi-parent correctness | all parents of merges present in closure and cited |
| Replacement validity | % suggested candidates that pass the policy and declared slot requirements on re-audit |
| Certificate replay | % bundles VERIFIED; % tampered bundles rejected with the right status |
| Rollback correctness | logical state equality before/after; intermediate state differed |
| Execution time | wall-clock per audit / simulation / verify (median, p95) on stated hardware |

## 4. Engineering test inventory target
30–50+ independently specified cases: source integrity, cycles, gaps, parser limits, rollback restoration, tamper
rejection, policy precedence (POLICY_SPEC §7), bridge safety (non-206 response, byte cap, redirect off-host).

## 5. Reporting rules
Report corpus selection criteria, counts, denominators, request bytes/time, failures and limitations. No claims of
superiority on incomparable tasks. A small audited dataset beats a large weakly resolved graph. Agent benchmark
(baseline vs MCP) only if time allows, with recorded real runs.

## 6. Baseline protocol

- Freeze the source manifest, policy bytes, expected paths and expected reason codes before running. Archive the CLI version, executable hash or package hash, commands, exit codes and raw scanner JSON. Compare exact pins only after confirming pin support or that the scanner consumed the frozen snapshot.
- Use the documented local-folder mode for `amagi-weights==0.1.0` with selected pinned files: `amagi-weights ./local-fixture --offline --depth 4 --json`. Check what ancestry it can reconstruct offline before scoring. Keep live Hub/head runs in a separate exploratory table if the scanner cannot take exact revisions. Label pinned-GGUF comparison unsupported when the scanner requires a full local weights file. [Pinned release and wheel checksum](https://pypi.org/project/amagi-weights/0.1.0/)
- Score closure sets and direct source differences on jointly supported cases. Report unavailable fields, omitted branches, unresolved parents and profiles that could not be expressed, with denominators. Keep the three-way policy metric and false PASS count for methods that can emit comparable approvals. Record scanner commercial terms and conditions verbatim as scanner outputs in the evaluation cache.

## 7. Results

### Controlled pilot · 6 December 2026

The six-case control used the same [public evidence pack](../data/evidence/PUBLIC_DEMO.md) and strict-permissive policy. All six were targeted denial-or-gap examples. [Pinned pilot receipt](../tests/evaluation/public-pilot-2026-12-06.json)

| Task | Observed result |
| --- | --- |
| Exact-pin card-only control | Five apparent approvals out of six. All five were false PASS against these full-policy prelabels. The sixth card-only result was BLOCK on the Llama distill case, whose conflicting sources yield full-policy UNKNOWN. |
| MCP model audits | Six out of six matched the preregistered outcomes, with zero approvals in these cases. |
| Ancestry-scanner capability | `amagi-weights 0.1.0` ran on six pinned local metadata folders with `--offline --depth 4 --json`. It returned the direct card labels and reported the parent references it did not fetch. Each output had exactly one lineage node. A remote-closure or card-versus-GGUF score is unavailable in this offline mode. Scanner commercial-use classifications remain separate. |
| Application remediation | The project was BLOCK. The tool listed four UNKNOWN candidates. The SmolLM2 135M simulation was UNKNOWN, the graph hashes showed restoration after a different intermediate state, and the repeated project audit remained BLOCK. |
| Certificate | The MCP verifier returned VERIFIED and recomputed the exported OneLLM BLOCK. |

The pilot ran over local stdio with six model audits and five application or verification calls. A scripted client froze tool inputs and collected a control receipt. Independent model-agent trials should use fresh contexts, the same prompt and model configuration, a fixed time and tool-call budget, randomized arm order, and hidden prelabels. Score source and closure accuracy on shared tasks. Score diagnosis, candidate approval, rollback, and certificate handling on application tasks. Keep caller decisions separate from tool outputs and report unsupported modes. The pilot's targeted denominator supports no representative accuracy estimate.

From `backend`, use a new scratch directory. The optional scanner flag copies pinned metadata from the [raw acquisition cache](../data/evidence/PUBLIC_DEMO.md). The MCP control itself uses the public pack.

```sh
uv run python -m tests.realdata.public_pilot --dir ../.tmp/public-pilot
uv run python -m tests.realdata.public_pilot --dir ../.tmp/public-pilot-scanner --scanner-cache ../data/cache/public-demo-recheck
uvx --from amagi-weights==0.1.0 amagi-weights --offline --depth 4 --json ../.tmp/public-pilot-scanner/scanner-inputs/*/
```

## 8. Frozen v0.1.0-mvp evaluation

Evaluated `4e0fd1fa725f575055a5aa65e61652d206eb2ec8` from a fresh detached checkout of `v0.1.0-mvp`. Runtime was Windows, Python 3.12.14, Relate 1.5.0, engine 0.3.0, and MCP SDK 2.3.0. Policy hashes, evidence-pack hashes, case inputs and observations are in the receipts. [Scripted release receipt](../tests/evaluation/results/v0.1.0-mvp/release-workflow.json) · [37-case receipt](../tests/evaluation/results/v0.1.0-mvp/cases.json)

| Check | Actual result |
| --- | --- |
| Fresh-checkout scripted replacement | Doey BLOCK → pinned SmolLM2 135M PASS under `publisher-documented-origin@1`. The same swap under `strict-permissive@1` returned BLOCK → UNKNOWN. Both restored the original graph and verified their certificates. |
| Published replacement certificate | Eight of eight native replay checks passed. Live refetch checked 122 sources and matched all 122, with 28 skipped according to the verifier and 24 requests. |
| Prelabels | **37/37 matched.** Each label ran once per reported matrix. The historical merge and distill cases retain their original parent omissions. The initialization case reviewed the publisher dossier, and the whole-source omission case checked against a separate catalog. Neither is an engine verdict. |
| Tagged backend suite | **245 passed, one Windows symlink test skipped, two network tests deselected.** The prelabel matrix and repeat invocations are kept separate from this suite count. |

### Shared metadata baselines

The same six pinned cards were projected from the public pack. The card-only screen read the target license label. The ancestry-aware screen followed all captured structured card parents and applied the same three-license allowlist to the reachable declarations. The scanner used its supported Hub-metadata interface against a loopback mirror whose repository IDs were bound to the captured revisions. All six scanner closure sets matched the card-ancestry closure, and its commercial-use classifications were kept separate from ModelVeto's organizational policy decisions. No GGUF, publisher-origin claims, or license-file bodies were supplied to the scanner comparison. [Scanner receipt](../tests/evaluation/results/v0.1.0-mvp/amagi.json)

| Screen | Apparent approvals among six preselected denial-or-gap cases |
| --- | ---: |
| Target-card license only | 5 |
| Card ancestry and license allowlist | 3 |
| ModelVeto under strict-permissive | 0 |

Card ancestry caught the restrictive upstream terms in the Doey and Gemma cases. Card ancestry alone still missed cases requiring conflict or root-evidence handling. These are counts of apparent approvals against this small full-policy case set, not prevalence or general scanner accuracy. Workflow outcomes such as candidate simulation, native rollback and certificate replay were measured separately.

### Independent coding-agent trials

Ran four fresh Codex CLI 0.159.2 sessions using `gpt-6.1-sol` at medium reasoning effort. Each pair used the same prompt, exact target and candidate revisions, output schema and seven-call ceiling. Order was baseline then MCP in pair 1 and reversed in pair 2. Baseline received fixed card observations and no MCP tools. Treatment added the six allowlisted local ModelVeto tools. The harness captured successful tool receipts separately from the model's text. Setup attempts with unavailable models, absent treatment configuration or denied treatment calls were excluded. [Agent receipt and prompt digest](../tests/evaluation/results/v0.1.0-mvp/agent-trials.json)

| Arm | Result on the same pinned task |
| --- | --- |
| Card-only agent, two sessions | Both returned UNKNOWN on current and candidate evidence. Neither claimed approval, rollback or certificate verification. |
| ModelVeto MCP agent, two sessions | Both found current BLOCK at pinned Meta Llama 3.2, selected pinned SmolLM2 135M as PASS, cited the bound publisher root, restored rollback and verified the PASS certificate. Both sets of tool receipts support the final answers. |

The two pairs test workflow completion on one case. They do not estimate general agent accuracy or compare runtime cost across tasks.

### Reproduce

Start with a fresh checkout of `v0.1.0-mvp` and install the tagged backend lockfile. Copy only the evaluation harness from this branch into the checkout. Keep the tagged source and data files unchanged.

```sh
# In the tagged checkout's backend directory
export DO_NOT_TRACK=1    # PowerShell: $env:DO_NOT_TRACK = '1'
uv sync --locked
uv run python -m app.mcp.demo
uv run python -m app.mcp.demo --policy policy:strict-permissive@1
uv run python -m app.cli replay ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin --store ../.tmp/independent-replay.rl --json
uv run python -m pytest -q

# Copy backend/tests/realdata/frozen_mvp_eval.py here from the evaluation branch
uv run python -m tests.realdata.frozen_mvp_eval --output ../.tmp/frozen-cases
```

For live refetch, run `npm --prefix tools/gguf-reader ci` from the tagged root, then run `uv run python -m app.cli verify ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin --refetch --json` from its backend. For the comparison scripts, run these from the evaluation branch using the backend environment and an already cached scanner package:

```sh
checkout=/path/to/fresh-tag-checkout    # PowerShell: $checkout = '<path>'
PY=backend/.venv/bin/python             # Windows: backend/.venv/Scripts/python.exe
uvx --from amagi-weights==0.1.0 amagi-weights --version
"$PY" tests/evaluation/run_amagi.py --pack "$checkout/data/evidence/public-demo-v1.json" --cases "$checkout/.tmp/frozen-cases/case-results.json" --output .tmp/amagi-release.json
"$PY" tests/evaluation/run_agent_trial.py --checkout "$checkout" --directory .tmp/agent-release --pairs 2 --model gpt-6.1-sol
```

### Integrity and deployment review

The tagged verifier rejects changed evidence, missing listed evidence, and a missing claim with declaring evidence still present. An independent catalog test detects an observation outside a valid bundle's scope. Offline integrity and live refetch of the listed sources cannot prove no source was omitted or authenticate an unsigned producer. The publisher policy accepts bound publisher declarations of pretraining. The reviewed SmolLM2 documents leave checkpoint initialization unspecified, and the stricter organizational-attestation policy continues to deny approval. [Evidence review](../tests/evaluation/EVIDENCE_REVIEW.md)

The tagged public API has a body cap, certificate path confinement, validated request models and isolated working copies. Its public policy selector still reaches a filesystem-capable policy loader. This was reported to Claude as a release blocker based on source inspection, with no hosted target or sensitive file tested. No newer deployment hardening commit was present during this review. [Immediate Claude handoff](../collaboration/handoffs/2026-12-06_1735_CODEX_MV-019-RELEASE-BLOCKER.md)

## 9. Model-coverage evaluation · 6 December 2026 (separate from the frozen v0.1.0-mvp results)

Recorded separately; the frozen `tests/evaluation/results/v0.1.0-mvp/` results are not modified. Evaluated branch
`agent/claude-model-coverage` (from `main` `bbc9b16`), engine 0.3.0, policies `policy:strict-permissive@1`
(`8630f8b3…`) and `policy:publisher-documented-origin@1` (`a0975faf…`); corpus: canonical snapshot
`modelveto-evidence-2026-12-06-coverage.json` (`3080c861…`, logical `22266d6e…`) vs the original
`modelveto-evidence-2026-12-06.json` (logical `1e06fbb3…`). Sample: every revision of each store (a targeted corpus, not
representative of Hugging Face) and six illustrative application manifests. Outputs:
`data/evaluation/model-coverage-2026-12-06/{comparison,scenarios-real,scenarios-illustrative-acme}.json`.
Headline (publisher policy): PASS 6 → 80, PASS roots 2 → 24, GGUF PASS 2 → 22, BLOCK unchanged (66), 0 false-approval
flags on the 196 shared revisions; strict-permissive byte-identical on shared revisions. Same-size-class approved
replacements 0/4 → 5/5 (post-hoc metric, disclosed). Illustrative ACME results are reported only in their own file.
Full report: `MODEL_COVERAGE_REPORT.md`.
