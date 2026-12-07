# ModelVeto real-world evidence feasibility

**6 December 2026 (IST)** · 190 public model revisions and 17 distinct GGUF headers inspected. Two card-versus-header license discrepancies reproduced on a fresh run. Declared two-hop lineage revealed independently checkable conflicts with an Apache-2.0/MIT/BSD-3-Clause allowlist.

**Lead demo.** DoeyLLM's OneLLM V1 GGUF card and header both advertise `apache-2.0`. The card names the OneLLM fine-tune, whose pinned card points to Meta's Llama 3.2 1B Instruct. The GGUF header also names Llama 3.2 1B Instruct as a base model. Meta's pinned card and license identify terms outside the example allowlist. A check of the top model's advertised license alone would miss the conflict. Use the DeepSeek Distill Llama quantization as a separate demo of conflicting source declarations.

## Sample and measurements

The [seed plan](data/fixtures/seeds/feasibility.yaml) starts with 26 handpicked model IDs across Llama, Gemma, Qwen, DeepSeek distill, older quantizations, fine-tunes and known merges. Ten anonymous Hub queries sorted by downloads descending targeted direct derivatives of Llama 3.1, Gemma 2 and Qwen 2.5, DeepSeek Distill Llama, GGUF conversions of Llama 3.2, Gemma 3 and Qwen Coder, MergeKit models, Llama-named models with Apache-2.0 metadata, and Gemma-named models with MIT metadata. The MergeKit query requested 22 results. Each other query requested 14. The exact parameters, order as returned, and retrieval times are in the [initial snapshot](data/evidence/feasibility-2026-12-06.json).

The crawler kept explicit seeds first, deduplicated repository IDs case-insensitively, and followed structured `cardData.base_model` references breadth first with depth four and a cap of 200 model lookups. It entered the crawl with 164 distinct seed IDs. It fetched README files, configs, adapter configs and conventional root-level license files listed in each revision's sibling inventory. It recorded missing expected paths and access failures. The initial GGUF list selected 16 repositories across the families, including historical headers and known permissive labels. It preferred a root-level, single-file Q4_K_M GGUF, then Q4_0, then lexical filename order. The Qwen baseline used the exact Q2_K artifact and SHA from the prior smoke test. A [fresh targeted replay](data/evidence/feasibility-targeted-2026-12-06.json) repeated both discrepancies and inspected the three newly identified policy-conflict candidates. This is a targeted sample with no prevalence estimate for the Hub.

| Run (IST) | Model revisions retrieved | Successful GGUF inspections | Hub HTTP requests | Hub body bytes | GGUF HTTP requests | GGUF body bytes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Initial, 15:09–15:11 | 190 | 14 | 810 | 4,590,887 | 94 | 94,000,000 |
| Targeted replay, 15:12–15:13 | 16, all in initial sample | 5, including 2 repeats | 72 | 427,089 | 46 | 46,000,000 |
| Combined | **190 distinct** | **17 distinct** | **882** | **5,017,976** | **140** | **140,000,000** |

The two live runs issued **1,022 HTTP requests** and read **145,017,976 body bytes**, excluding setup probes, smoke tests, HTTP headers and unread response bodies. Counts include redirect hops and retries within acquisition. The GGUF reader required HTTP 206 and a matching `Content-Range` before reading each body. It used anonymous requests with a 16 MB default cumulative cap and a 32-request cap per artifact. No full weight file was downloaded. A separate body-free pass sent one HEAD request per pinned artifact, with redirects disabled. All 17 received an immediate 302 to `us.aws.cdn.hf.co`. The allowlist also covers exact documented CDN/LFS edges and known HTTP Xet bridge hosts. [Hugging Face download host documentation](https://huggingface.co/docs/hub/en/models-downloading)

## Confirmed conflicts with the example allowlist

Use a closure-wide allowlist of `apache-2.0`, `mit`, and `bsd-3-clause`. Each upstream license below is outside that allowlist. Reading the sources establishes the specific rule conflicts. `BLOCK / LICENSE_NOT_ALLOWED` is the expected outcome for these paths once evaluated by MV-009.

| Model at pinned revision | Independently checked evidence |
| --- | --- |
| `DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba` | Its card declares Apache-2.0 and the OneLLM V1 fine-tune. The intermediate card at `74f1e86e74e2f2d23176df07281d66eb5ba2b16a` also declares Apache-2.0 and lists Meta's model. The GGUF declares Apache-2.0 and embeds Meta's repo as base model 0. Meta's revision `9213176726f574b556790deb65791e0c5aa438b6` declares `llama3.2` and supplies the license text. [GGUF repo card](https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF/blob/a943905f9d0fe4bb21beaca5702b9e75cd9e16ba/README.md) · [Fine-tune card](https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it/blob/74f1e86e74e2f2d23176df07281d66eb5ba2b16a/README.md) · [Meta license](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct/blob/9213176726f574b556790deb65791e0c5aa438b6/LICENSE.txt) |
| `DoeyLLM/OneLLM-Doey-ChatQA-V1-Llama-3.2-1B-Q8_0-GGUF@5bb6b1988062fe1d8811c77c0a7edef16a04a9ee` | A parallel two-hop path through the ChatQA fine-tune at `74e0b77cf9c109c4bd3673ec7cdd07215f9917a3` reaches the same pinned Meta revision. The GGUF also reports Apache-2.0 and embeds the Meta repo. The artifact names an upstream base whereas the card names the immediate source. These declarations can describe different levels of the same path. [GGUF repo card](https://huggingface.co/DoeyLLM/OneLLM-Doey-ChatQA-V1-Llama-3.2-1B-Q8_0-GGUF/blob/5bb6b1988062fe1d8811c77c0a7edef16a04a9ee/README.md) · [Fine-tune card](https://huggingface.co/DoeyLLM/OneLLM-Doey-ChatQA-V1-Llama-3.2-1B/blob/74e0b77cf9c109c4bd3673ec7cdd07215f9917a3/README.md) |
| `lemuralabs/Gemma-2B-Uncensored-GGUF@6fa789156dcfa02b12afa823dbce86c740a7558f` | The Apache-2.0 card names `google/gemma-2-2b-it@299a8560bedf22ed1c72a8a11e7dce4a7f9f51f8`, which names `google/gemma-2-2b@c5ebcd40d208330abc697524c919956e692655cf`. Both Google cards declare `gemma`. The inspected GGUF reports its architecture and omits license and base-model keys. [Derivative](https://huggingface.co/lemuralabs/Gemma-2B-Uncensored-GGUF/blob/6fa789156dcfa02b12afa823dbce86c740a7558f/README.md) · [Instruction model](https://huggingface.co/google/gemma-2-2b-it/blob/299a8560bedf22ed1c72a8a11e7dce4a7f9f51f8/README.md) · [Base model](https://huggingface.co/google/gemma-2-2b/blob/c5ebcd40d208330abc697524c919956e692655cf/README.md) |

## Verified card-versus-artifact discrepancies

| Revision and inspected artifact | Pinned README license | GGUF `general.license` | Ancestry evidence |
| --- | --- | --- | --- |
| `unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936e16dfde29dcc00be71145d4d5ce8ed53` · `DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf` | `llama3.1` | `mit` | Both sources name `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`. Its pinned card advertises MIT in front matter and explicitly describes the Llama 3.1 base and its license in prose. There is no structured `base_model` on that intermediate revision. [Quantization card](https://huggingface.co/unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF/blob/615f8936e16dfde29dcc00be71145d4d5ce8ed53/README.md) · [DeepSeek card](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Llama-8B/blob/6a6f4aa4197940add57724a7707d069478df56b1/README.md) · [Meta base license](https://huggingface.co/meta-llama/Llama-3.1-8B/blob/d04e592bb4f6aa9cfee91e2e20afa771667e1d4b/LICENSE) |
| `unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d15544a2a5e07439592b9a0965b6445fbd34` · `DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf` | `apache-2.0` | `mit` | Both sources name `deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B`. Both license labels satisfy the example allowlist at this node. The source difference still belongs in the evidence view. [Quantization card](https://huggingface.co/unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF/blob/3cb4d15544a2a5e07439592b9a0965b6445fbd34/README.md) |

Under the proposed policy semantics, the first row's mixed allowed and outside-allowlist labels yield an expected `UNKNOWN` for the quantization's own license check when both claims are recognized and no explicit deny is configured. A separately established upstream rule conflict can still block the closure. Header labels are publisher-supplied evidence. These findings concern declared policy and source agreement.

## Additional validated cases and gaps

| Case | Evidence |
| --- | --- |
| Qwen 2.5 0.5B Instruct GGUF | The pinned README declares Apache-2.0 and a parent. The Q2_K header at the same revision has neither license nor base-model keys. The card of the resolved parent at `7ae557604adf67be50417f59c2c2f167def9a775` points to `Qwen/Qwen2.5-0.5B`, whose metadata was outside this run's 200-lookup budget. [Quantization card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/blob/9217f5db79a29953eb74d5343926648285ec7e67/README.md) · [Parent card](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct/blob/7ae557604adf67be50417f59c2c2f167def9a775/README.md) |
| OpenGVLab InternVL2.5-1B | The MIT card explicitly lists two parents and labels the relationship `merge`. Both parents were resolved. The pinned InternViT parent card lists an additional parent under a `finetune` relationship. This is a branched declared lineage. [Merge card](https://huggingface.co/OpenGVLab/InternVL2_5-1B/blob/9d423ea1ae9f893897ee3f7493141073f5afcf22/README.md) · [InternViT parent](https://huggingface.co/OpenGVLab/InternViT-300M-448px-V2_5/blob/8f86a5e87697180b439811ca69fabbfccd38d996/README.md) |
| MythoMax L2 13B GGUF | The quantization and source cards advertise `other`, which remains unresolved under the sample allowlist. The inspected GGUF contains no selected license key. The source card lacks structured ancestry fields, so prose alone does not produce a captured multi-parent edge. [Quantization card](https://huggingface.co/TheBloke/MythoMax-L2-13B-GGUF/blob/afaa206f2acab3d6b9cbb84da031da59ddf3f16a/README.md) · [Source card](https://huggingface.co/Gryphe/MythoMax-L2-13b/blob/58e77dd48a65176f97f6f376c93efe9caad9c130/README.md) |
| Bartowski Gemma 2 2B IT GGUF | The card and Q4_K_M header both say `gemma`. The header omits base-model keys. [Card](https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/blob/855f67caed130e1befc571b52bd181be2e858883/README.md) |
| Bartowski SmolLM2 135M Instruct GGUF | The card and Q4_K_M header both say `apache-2.0`. The card declares an upstream model and the header omits base-model keys. [Card](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/blob/09816acd5d99df7be770d85ea30822623dab342c/README.md) |
| Unsloth Mistral Nemo Instruct GGUF | The card advertises Apache-2.0. Both card front matter and the inspected header omit a structured parent. The header also omits a license key. [Card](https://huggingface.co/unsloth/Mistral-Nemo-Instruct-2407-GGUF/blob/6ce5144b3ed09c5cf26c7c127f7fb2e67de659d3/README.md) |
| Gated configs and refused redirects | Meta Llama 3.2 Instruct and both Google Gemma 2 revisions exposed public cards while their `config.json` reads were denied. The initial sample had seven repo-level 401/403 results, three refused API redirects and 57 unresolved frontier IDs due to the model cap. The two initially requested Bartowski artifacts with no inspected header had repo-level access failures. A 401/403 alone leaves repository visibility unresolved. [Machine-readable gaps](data/evidence/feasibility-2026-12-06.json) |

Across the initial snapshot, 27 pinned cards had no license field, 32 had no structured `base_model`, and seven Hub model records declared multiple parents. The 760 expected or inventoried files yielded 302 reads, 449 missing paths and nine access denials. Many missing paths were optional adapter configuration or conventional license filenames. An absent field is recorded as missing evidence.

## Reproduce

Install the pinned Node package from the repository root with `npm --prefix tools/gguf-reader ci`. Run the following commands from `backend`. Choose a fresh cache directory for independent network reads. The replay command prints counters and writes a manifest with pinned URLs, selected claims and evidence status. Raw source caches remain local.

```sh
# Initial method against current Hub results
uv run python -m app.ingestion.feasibility --cache ../data/cache/fresh-discovery

# Exact pinned replay of the initial sample
uv run python -m app.ingestion.feasibility --replay ../data/evidence/feasibility-2026-12-06.json --cache ../data/cache/fresh-initial

# Both discrepancies, both Doey two-hop paths, Gemma path and branched InternVL
uv run python -m app.ingestion.feasibility --replay ../data/evidence/feasibility-targeted-2026-12-06.json --cache ../data/cache/fresh-targeted --output ../data/cache/targeted-replay.json

# The main demo in isolation
uv run python -m app.ingestion.feasibility --replay ../data/evidence/feasibility-targeted-2026-12-06.json --repo DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF --repo DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it --repo meta-llama/Llama-3.2-1B-Instruct --cache ../data/cache/demo --output ../data/cache/demo.json

# Original cache, zero network requests
uv run python -m app.ingestion.feasibility --offline --replay ../data/evidence/feasibility-2026-12-06.json --output ../data/cache/feasibility-offline.json

# Controlled pinned-source tests
uv run pytest -q -m network tests/test_gguf_bridge.py tests/test_hub_ingestion.py
```

For each license discrepancy, compare `models[].pinned_claims.license` with `artifacts[].result.general."general.license"` for the same repository in `targeted-replay.json`. For the three lineage conflicts, match each `models[].pinned_claims.base_model` repository ID to the corresponding `models[].id` and inspect the upstream `pinned_claims.license`. Check `artifacts[].result.base_models` for the Doey header's independent upstream declaration. For the Qwen control, inspect `keys_present` and confirm `general.license` and `general.base_model.count` are absent. The initial snapshot includes the MythoMax, Bartowski and Mistral controls. The offline replay retained all 190 model rows and 14 successful header outputs with zero network requests.

## Limits

- Parent repository names generally omit a SHA. Each ancestor SHA identifies the revision observed by the crawl. The publisher's training-time revision can remain unknown.
- The crawler reads declared parent fields and captures adapter config hints. It leaves prose interpretation, artifact-versus-card ancestry reconciliation, and legal interpretation of license text to later steps. Alternate artifact header contents can differ within a repository, and the sample inspected one file per selected repository.
- It supports exact HF/CDN redirects and same-path Hub metadata or pinned resolve-cache redirects. Repository renames can require manual resolution. Other regions may take different storage paths. Names outside the configured metadata paths and historical removals can limit replay.
- File-size and request caps bound what is readable. Missing bytes and unknown/custom license labels remain unresolved. Byte counts measure response payloads delivered to the acquisition code. Header field strings can be truncated to 4 KiB and the bridge leaves parameter count unset.
- Production policy evaluation, graph reconciliation, and certificate replay belong to separate tasks. Expected policy outcomes here come from the named rule and manually checked sources. Coordinator and human review remain pending.
