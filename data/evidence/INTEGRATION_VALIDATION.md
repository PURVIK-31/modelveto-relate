# ModelVeto real evidence integration

**6 December 2026** · API contract `mv-api/0.2` · reviewed against `main@ca4d67a`

The [canonical OneLLM records](mv007-onellm-v1-records.json) and artifact/revision IDs in the [fresh replay snapshot](integration-validation-2026-12-06.json) are ready for MV-007. The integrated graph writer accepted the records in a scratch Relate store. An isolated preview of Claude's subsequent reconciliation commit confirmed the real audit and offline certificate replay. No foundation attestation was added.

## OneLLM V1 and the Unsloth discrepancies

| Exact revision | Pinned source finding |
| --- | --- |
| `DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba` | `cardData.license` is `apache-2.0` and `cardData.base_model` points to the immediate OneLLM fine-tune. The inspected `onellm-doey-v1-llama-3.2-1b-it-q8_0.gguf` says `general.license=apache-2.0`, `general.architecture=llama`, and `general.base_model.count=1`. Its `general.base_model.0.repo_url` points directly to Meta Llama 3.2 1B Instruct. [Pinned README](https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF/resolve/a943905f9d0fe4bb21beaca5702b9e75cd9e16ba/README.md) |
| `DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it@74f1e86e74e2f2d23176df07281d66eb5ba2b16a` | The card's reported license is `apache-2.0`, and the one-entry `cardData.base_model` list names `meta-llama/Llama-3.2-1B-Instruct`. [Pinned README](https://huggingface.co/DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it/resolve/74f1e86e74e2f2d23176df07281d66eb5ba2b16a/README.md) |
| `meta-llama/Llama-3.2-1B-Instruct@9213176726f574b556790deb65791e0c5aa438b6` | The card reports `llama3.2`. The pinned legal text identifies the Llama 3.2 Community License Agreement. Its SHA-256 is `0b4284c1f87029e67654c7953afa16279961632cf73dcfe33374c4c2f298fa35`. The config remained gated and the public card and license were available. [Pinned README](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct/resolve/9213176726f574b556790deb65791e0c5aa438b6/README.md) · [Pinned license](https://huggingface.co/meta-llama/Llama-3.2-1B-Instruct/resolve/9213176726f574b556790deb65791e0c5aa438b6/LICENSE.txt) |
| `unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF@615f8936e16dfde29dcc00be71145d4d5ce8ed53` | The pinned card reports `llama3.1`; the `DeepSeek-R1-Distill-Llama-8B-Q4_K_M.gguf` header reports `mit`. Both sources name `deepseek-ai/DeepSeek-R1-Distill-Llama-8B`. [Pinned README](https://huggingface.co/unsloth/DeepSeek-R1-Distill-Llama-8B-GGUF/resolve/615f8936e16dfde29dcc00be71145d4d5ce8ed53/README.md) |
| `unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF@3cb4d15544a2a5e07439592b9a0965b6445fbd34` | The pinned card reports `apache-2.0`; the `DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf` header reports `mit`. Both sources name `deepseek-ai/DeepSeek-R1-Distill-Qwen-1.5B`. [Pinned README](https://huggingface.co/unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF/resolve/3cb4d15544a2a5e07439592b9a0965b6445fbd34/README.md) |

The replay re-read five pinned model revisions and three GGUF headers from an empty cache. It used **22 Hub requests (157,693 body bytes)** and **28 GGUF requests (28,000,000 body bytes)**. Headers took 10, 10 and 8 HTTP attempts for OneLLM, Distill Llama and Distill Qwen, respectively. Counts include redirect hops. The card and header names in OneLLM can refer to different levels in the same lineage. The publisher supplied repository names, and the recorded ancestor SHAs are the revisions checked in this replay. The first case establishes an upstream license outside the example organization's allowlist. The latter two document metadata differences. Any policy verdict remains scoped to the rule and available evidence.

## Real replacement candidates

Use a target slot of text generation, `llama` architecture, a single GGUF and at most one billion parameters. The SmolLM2 team documents its pretraining data and methods for both base models. The instruct cards name those models as parents, and the GGUF cards name the corresponding instruct revisions by repository. All six pinned cards declare Apache-2.0 and headers corroborate it for the two artifacts. [Publisher paper, pretraining and small-model sections](https://openreview.net/pdf?id=3JiCl2A14H)

| Candidate | Verified fit and remaining evidence |
| --- | --- |
| `bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c` | Best documented slot match. Hub task `text-generation`; Q4_K_M header `general.architecture=llama`; 134,515,008 declared tensor parameters. [Quantization card](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/blob/09816acd5d99df7be770d85ea30822623dab342c/README.md) · [Instruct card](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/blob/12fd25f77366fa6b3b4b768ec3050bf629380bac/README.md) · [Base card](https://huggingface.co/HuggingFaceTB/SmolLM2-135M/blob/93efa2f097d58c2a74874c7e644dbc9b0cee75a2/README.md) |
| `HuggingFaceTB/SmolLM2-360M-Instruct-GGUF@593b5a2e04c8f3e4ee880263f93e0bd2901ad47f` | Publisher conversion. Q8_0 header `general.architecture=llama`; 361,821,120 declared tensor parameters. The GGUF repo's Hub task is unset; its card and named instruct revision document text-generation use. The strict typed slot still needs a task fact bound to the candidate revision. [Conversion card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF/blob/593b5a2e04c8f3e4ee880263f93e0bd2901ad47f/README.md) · [Instruct card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct/blob/a10cc1512eabd3dde888204e902eca88bddb4951/README.md) · [Base card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M/blob/f8027fd0eaeea54caa13c31d31b9fdc459c38b49/README.md) |

The counts are sums of declared GGUF tensor shapes. They support a size check, and functional equivalence remains untested. The publisher documentation is positive training-origin evidence. The shipped policy accepts only `org_attestation` for a foundation root. Both candidates remain unapproved pending a real organizational decision at the exact root pin. No attestation was inferred from the empty root parent field. The candidate runs used **27 Hub requests (67,775 body bytes)** and **8 GGUF requests (8,000,000 body bytes)** including the initial probe for the unavailable official 135M GGUF repo. [Pinned candidate records](replacement-candidates-2026-12-06.json)

## Reproduce and inspect

Use the installed pinned Node package and run from `backend`. Provide a fresh cache path for an independent replay.

```sh
uv run python -m app.ingestion.feasibility --replay ../data/evidence/integration-validation-2026-12-06.json --cache ../data/cache/recheck-five --output ../data/cache/recheck-five.json --evidence-output ../data/cache/recheck-five-records.json
uv run python -m app.ingestion.feasibility --seeds ../data/fixtures/seeds/replacements.yaml --max-models 16 --cache ../data/cache/recheck-replacements --output ../data/cache/recheck-replacements.json
uv run pytest -q tests/test_ingestion_contract_02.py tests/certificates
```

For each source, the snapshots include the exact `/resolve/<sha>/` URL, captured digest and timestamp where available. In the live runs, raw document bytes are stored hex-encoded under `<cache>/hub/`, keyed by SHA-256 of URL, NUL and revision. Search the cache by the exact recorded URL. GGUF normalized results are stored under `<cache>/gguf/<sha256(url)>.json`; full artifact bytes and raw header buffers are discarded. Canonical GGUF evidence hashes the selected field excerpt. The selected excerpt is reconstructible from the normalized header output. Compare selected fields rather than elapsed times and retrieval timestamps.

## Selective expansion

After the compatibility test and primary replay passed, [14 discovery strata](../fixtures/seeds/expansion.yaml) added a larger MergeKit set, GGUF groups across six families, declared Qwen adapters and fine-tunes, and targeted license labels. The crawl prepended the first 190 validated repos, used download order within each query and deduplicated. The discovered seeds filled the 565-attempt cap. Additional parents were linked where already captured and otherwise recorded in the frontier. Cache reuse preserved the original pinned observations. The run retrieved **565 revisions**, including **375 newly captured repo IDs**, and found **30 multi-parent Hub records**. It used **1,450 new Hub requests** and read **9,316,386 body bytes**, with 501 cache hits. [Expanded pinned snapshot](expansion-2026-12-06.json)

Of 565 pinned cards, 66 (11.7%) lacked a structured parent field and 91 (16.1%) lacked a structured license field. Of 2,260 attempted or inventoried source paths, 833 were read, 1,418 were missing, and nine were denied. Many missing paths were optional config or conventional license filenames. The model cap left 262 unique frontier IDs outside acquisition, including candidates returned after the selection cut. Every attempted repo metadata read succeeded. These fractions describe the targeted sample.

A follow-up selected five GGUF repositories from the expansion with either a captured two-hop lineage or a captured merge parent. It covered distinct Llama, Qwen, Gemma and Falcon examples. Three headers parsed. The Glistening Gem merge derivative and the Gemma 4 conversion hit the 16 MB per-artifact cap. The pass used **17 Hub requests (112,012 body bytes)** and **56 GGUF requests (56,000,000 body bytes)**. The snapshot keeps both capped failures. [Selected GGUF artifacts and pins](expansion-gguf-2026-12-06.json)

```sh
uv run python -m app.ingestion.feasibility --seeds ../data/fixtures/seeds/expansion.yaml --seed-snapshot ../data/evidence/feasibility-2026-12-06.json --max-models 565 --cache ../data/cache/feasibility --output ../data/cache/expansion.json
uv run python -m app.ingestion.feasibility --replay ../data/evidence/expansion-gguf-2026-12-06.json --cache ../data/cache/recheck-expansion-gguf --max-models 12 --output ../data/cache/recheck-expansion-gguf.json
```

## Isolated MV-007 smoke check

Claude's `f4890a5` preview loaded 11 revisions, five artifacts and 313 evidence records with no cache misses, no foundation claims and zero graph invariant violations. OneLLM returned `BLOCK` with `LICENSE_NOT_ALLOWED` at the pinned Meta revision. The graph retained the two-hop route through OneLLM's fine-tune, and the shortest explanation used the header's direct route to Meta. The SmolLM2 135M revision returned `UNKNOWN` with `UNDECLARED_ROOT`. A local OneLLM certificate replay independently returned `VERIFIED` and recomputed `BLOCK` from three revisions and 81 evidence files. The check used scratch files and did not synchronize Claude's preview code into the feature branch.

After MV-007 integration, repeat the smoke commands from `backend` with the acquisition caches from this run.

```sh
uv run python -m app.evidence.corpus --store ../.tmp/mv007-check.rl --snapshot '../data/evidence/integration-validation-2026-12-06.json=../data/cache/integration-validation' --snapshot '../data/evidence/replacement-candidates-2026-12-06.json=../data/cache/replacements'
uv run python -m app.cli audit --store ../.tmp/mv007-check.rl --policy ../data/policies/strict-permissive.yaml --json DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba
uv run python -m app.cli export-cert --store ../.tmp/mv007-check.rl --policy ../data/policies/strict-permissive.yaml --revision DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba --out ../.tmp/mv007-check-cert
uv run python -m app.cli verify ../.tmp/mv007-check-cert --json
```
