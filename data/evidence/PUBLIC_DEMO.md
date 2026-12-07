# Public offline demonstration

The [public evidence pack](public-demo-v1.json) contains 26 real pinned model revisions, eight inspected GGUF artifacts, and 657 selected source records. It includes the Doey demo, both Unsloth discrepancies, the Gemma path, the branched InternVL case, Qwen 0.5B and Coder, and both SmolLM2 candidates. Missing and gated source fields remain visible.

## Foundation evidence

HuggingFaceTB's pinned cards attribute 2 trillion training tokens to SmolLM2-135M and 4 trillion to SmolLM2-360M. The publishers' paper corroborates both and documents their separate one-stage pretraining, training data mixture, supervised fine-tuning and preference optimization. It explicitly links the model cards. Source IDs, exact body hashes and byte counts are in the [publisher evidence dossier](smollm2-publisher-origin.json). [SmolLM2 paper §6](https://arxiv.org/html/2502.02737v1#S6) · [135M base card](https://huggingface.co/HuggingFaceTB/SmolLM2-135M/blob/93efa2f097d58c2a74874c7e644dbc9b0cee75a2/README.md) · [360M base card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M/blob/f8027fd0eaeea54caa13c31d31b9fdc459c38b49/README.md)

Both satisfy a criterion of positive, publisher-authored, model-specific documentation of a pretraining run, with independent source locations and exact captured revision binding. The reviewed size-specific sources leave checkpoint initialization unspecified. A policy requiring an explicit no-upstream-checkpoint statement would need more evidence. The integrated policy only accepts `org_attestation` as foundation evidence. The proposed general publisher-origin criteria were absent from the integrated policy at the reviewed baseline. This assessment supplies the sources for a policy decision, and no organizational claim was created.

| Candidate artifact at a pinned revision | Complete declared ancestry and verified constraints |
| --- | --- |
| `bartowski/SmolLM2-135M-Instruct-GGUF@09816acd5d99df7be770d85ea30822623dab342c` · `SmolLM2-135M-Instruct-Q4_K_M.gguf` | The Apache-2.0 card names `HuggingFaceTB/SmolLM2-135M-Instruct@12fd25f77366fa6b3b4b768ec3050bf629380bac`, whose card names the pinned 135M base above. All three cards and the GGUF's `general.license` say Apache-2.0. The artifact declares `llama` with 134,515,008 tensor parameters and the quantization repo declares `text-generation`. [Quantization card](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/blob/09816acd5d99df7be770d85ea30822623dab342c/README.md) · [Fine-tune card](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/blob/12fd25f77366fa6b3b4b768ec3050bf629380bac/README.md) |
| `HuggingFaceTB/SmolLM2-360M-Instruct-GGUF@593b5a2e04c8f3e4ee880263f93e0bd2901ad47f` · `smollm2-360m-instruct-q8_0.gguf` | The conversion card names `HuggingFaceTB/SmolLM2-360M-Instruct@a10cc1512eabd3dde888204e902eca88bddb4951`, whose card names the pinned 360M base above. All three cards and the inspected header declare Apache-2.0. The artifact declares `llama` with 361,821,120 tensor parameters. The upstream instruct revision has a text-generation tag, and the conversion repo's own Hub task tag is unset. [Conversion card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct-GGUF/blob/593b5a2e04c8f3e4ee880263f93e0bd2901ad47f/README.md) · [Fine-tune card](https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct/blob/a10cc1512eabd3dde888204e902eca88bddb4951/README.md) |

The GGUF headers omit base-model keys for these two conversions. Ancestry comes from the pinned card declarations. Parent repo names generally omit revisions. The named SHAs identify the exact observed upstream cards, not authenticated training-time pins. Architecture naming does not establish weight inheritance. Under strict-permissive, missing accepted root evidence still prevents either replacement from being approved.

## Rebuild and replay

Install the locked Python dependencies with `uv sync --locked` from `backend`. The following commands work without Node, a crawler cache, or access to the original sources after dependency setup. Use a new scratch path.

```sh
export DO_NOT_TRACK=1    # PowerShell: $env:DO_NOT_TRACK = '1'
uv run python -m app.ingestion.public_corpus rebuild --store ../.tmp/public-demo.rl
uv run python -m app.cli apply-manifest ../data/manifests/demo-local-assistant.yaml --store ../.tmp/public-demo.rl
uv run python -m app.cli audit-project app:demo-local-assistant --store ../.tmp/public-demo.rl --json
uv run python -m app.cli suggest app:demo-local-assistant --slot chat --store ../.tmp/public-demo.rl --json
uv run pytest -q tests/realdata
```

The application manifest uses illustrative wiring over real evidence. The pack holds observations. The importer validates canonical evidence IDs, runs the integrated reconciler and checks native store invariants. Stored hashes identify selected pack contents. They do not authenticate training or publisher provenance.

## Reacquire and inspect

Install the GGUF reader with `npm --prefix tools/gguf-reader ci` at the repo root, then run from `backend`:

```sh
uv run python -m app.ingestion.feasibility --seeds ../data/fixtures/seeds/public-demo.json --max-models 26 --cache ../data/cache/public-demo-recheck --output ../data/cache/public-demo-recheck.json
uv run python -m app.ingestion.public_corpus pack --snapshot ../data/cache/public-demo-recheck.json --cache ../data/cache/public-demo-recheck --output ../.tmp/public-demo-recheck.json
curl --fail --silent --show-error --max-redirs 0 --max-time 20 --max-filesize 3000000 --output ../.tmp/smollm2-arxiv.html https://arxiv.org/html/2502.02737v1
python -c "import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], 'rb').read()).hexdigest())" ../.tmp/smollm2-arxiv.html
```

Packing the same capture twice yields identical bytes. Reacquisition records new retrieval timestamps and source byte hashes, so compare selected fields and hashes as appropriate. arXiv may regenerate HTML presentation markup for the same paper version. The paper byte hash identifies the recorded response, while its version and section identify the declaration.

The initial acquisition recorded 131 Hub requests and 571,226 body bytes, plus 60 GGUF requests and 60,000,000 body bytes. The paper fetch read 280,310 bytes via one request without following redirects. No full weight file was read. The initial bounded pass resolved previously missing `Qwen/Qwen2.5-0.5B@060db6499f32faf8b98477b0a26969ef7d8b9987` and `OpenGVLab/InternViT-300M-448px@fe158954b3b9bbc92a37fd24a78912173910558a`. The exact seed manifest now pins both.

## Redistribution and attribution

The pack and dossier contain normalized factual metadata, source digests, references and original project summaries. They exclude copied model-card prose, upstream license documents, full GGUF headers and weights. The repository's MIT license covers the project-authored pack format, code and notes. The publisher's paper is CC BY 4.0 and is attributed in the dossier. Model license labels in the pack are source declarations. Obtain the model files and applicable terms from the referenced publisher if you use those artifacts.
