<p align="center"><img src="frontend/public/brand/modelveto-logo.png" alt="ModelVeto: Trace, Audit, Replace, Verify AI models" width="560"></p>

<h3 align="center">A proof-carrying firewall for AI model dependencies.<br><em>Trust the lineage, not the label.</em></h3>

<p align="center">
  <a href="https://modelveto.vercel.app"><b>Live app</b></a> ·
  <a href="https://modelveto-api.onrender.com/api/health">Live API</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#reproduce-and-verify">Reproduce</a> ·
  <a href="docs/ARCHITECTURE.md">Architecture</a>
</p>

Built for the **Relate by Neo4j Hackathon 2026** on [Relate](https://relatedb.ai), the embedded openCypher graph database.
The hosted API runs on a free tier and may take up to a minute to wake up on the first request.

---

## The problem

Teams and coding agents pick pretrained models by the license and task printed on the model card. But a model is
rarely standalone: it is a quantization of a fine-tune of a merge of a base model, and every link in that chain carries
its own license. Model cards, Hub tags, GGUF headers and license files often disagree or say nothing. A model labelled
`apache-2.0` can sit on top of a base model whose terms your organization does not accept.

## What ModelVeto does

ModelVeto builds an evidence-backed lineage graph in Relate and runs four steps:

| Step | What happens |
|---|---|
| **AUDIT** | Pin a model (or an application manifest) to exact Hugging Face commits and evaluate an explicit policy against its **entire ancestry**: `PASS`, `BLOCK` or `UNKNOWN`. |
| **EXPLAIN** | Show the lineage graph, the ancestor that decided the verdict, the policy rule, and the pinned source evidence behind every claim. |
| **REPLACE** | Search for candidates that satisfy the application's requirements (task, architecture, parameter budget, format) and simulate the swap inside a **native Relate transaction that is always rolled back**, proving the graph is restored. |
| **VERIFY** | Export a portable certificate. Anyone can recompute the verdict offline (no LLM, no network) or replay it into a fresh Relate store. |

Only `PASS` is auto-approved. Missing, contradictory or unaccepted evidence produces `UNKNOWN`, never a guess.

### The demo finding (real, pinned evidence)

`DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f` declares `apache-2.0` on its card and in its GGUF header.
ModelVeto follows **two independent ancestry routes** (the card's parent and the GGUF header's base model) back to
`meta-llama/Llama-3.2-1B-Instruct`, whose `llama3.2` license is outside the permissive allowlist, so it is **BLOCKED**.
It then finds SmolLM2 replacements that **PASS** under the `publisher-documented-origin` policy, simulates the swap with
verified rollback, and exports a certificate that re-verifies offline.

| Application (illustrative wiring, real model evidence) | Original | Replacement under `publisher-documented-origin@1` |
|---|---|---|
| demo-local-assistant (llama arch, ≤2B, GGUF) | OneLLM-Doey Q8_0 GGUF: **BLOCK** | SmolLM2-1.7B-Instruct-GGUF: **PASS** (SmolLM2-135M, the original MVP demo, also PASS) |
| edge-summarizer (≤3B, GGUF) | gemma-2-2b-it GGUF: **BLOCK** | Qwen3-1.7B-GGUF: **PASS** |
| research-notebook (≤4.1B, GGUF) | Qwen2.5-3B-Instruct GGUF: **UNKNOWN** | Qwen3-4B-GGUF: **PASS** |
| support-server (≤7.5B) | Llama-3.1-Tulu-3-8B-SFT: **BLOCK** | Qwen3-4B-Base: **PASS** |
| workstation-copilot (≤9B, GGUF) | Meta-Llama-3.1-8B-Instruct GGUF: **BLOCK** | Qwen3-8B-GGUF: **PASS** |
| visual-qa (image-text-to-text, ≤13B) | gemma-3-12b-it: **BLOCK** | *No compliant replacement found under this policy.* |

Every replacement above was picked by the live search (never hardcoded) and has a committed certificate in
[`data/certificates/real/scenarios/`](data/certificates/real/scenarios/) that verifies offline and replays natively.

## Why Relate

The core questions are graph questions, and Relate answers them in one embedded file:

- **Multi-hop, multi-parent ancestry.** `(:ModelRevision)-[:DERIVED_FROM*1..12]->(:ModelRevision)` closures with merges,
  cycles and depth limits handled explicitly.
- **Reverse impact.** "Which applications are affected if this base model's license changes?" is one Cypher traversal
  from `Application → DependencySlot → ModelRevision ← DERIVED_FROM*`.
- **What-if inside a real transaction.** Replacements are applied to the live graph inside a Relate transaction that is
  always rolled back. A canonical logical snapshot hash is taken before, during and after: `before == after ≠ during`.
- **Single-file storage mode.** The whole application graph is one persistent `.rl` file,
  [`data/modelveto.rl`](data/modelveto.rl), committed to the repo and rebuilt byte-for-byte-equivalent (same logical
  snapshot) from a committed evidence snapshot.
- **Same engine in the browser.** The frontend runs ancestry queries on the same data with **Relate WASM**
  (`@relate/relate-wasm`).

`relate info --database data/modelveto.rl` (Relate v1.5.0):

```
layout: .rl bundle
codec: parquet
format version: 5
total bytes: 13721600
nodes (at checkpoint LSN 16): 7731
relationships (at checkpoint LSN 16): 9004
indexes: 14   constraints: 14  (unique id on every node label)
```

## Graph model

```mermaid
graph LR
  App[Application] -- HAS_SLOT --> Slot[DependencySlot]
  Slot -- USES --> Rev[ModelRevision]
  Repo[ModelRepository] -- HAS_REVISION --> Rev
  Rev -- DERIVED_FROM --> Rev
  Rev -- HAS_ARTIFACT --> Art[Artifact GGUF]
  Rev -- HAS_CLAIM --> LC[LicenseClaim]
  Rev -- HAS_CLAIM --> AC[AncestryClaim]
  Rev -- HAS_CLAIM --> FC[FoundationClaim]
  AC -- DECLARES_PARENT --> Repo
  LC -- SUPPORTED_BY --> Ev[SourceEvidence]
  AC -- SUPPORTED_BY --> Ev
  FC -- SUPPORTED_BY --> Ev
  LC -- CONFLICTS_WITH --> LC
  Rev -- HAS_GAP --> Gap[EvidenceGap]
  Dec[DependencyDecision] -- UNDER_POLICY --> Pol[Policy]
  Pol -- HAS_RULE --> Rule[PolicyRule]
  Dec -- CITES --> Ev
```

- **Evidence is immutable.** Every observation (model card field, Hub tag, GGUF header key, license file hash,
  publisher document excerpt) is a content-addressed `SourceEvidence` node pinned to a commit SHA.
- **Claims are reconciled, not overwritten.** Disagreeing sources become separate claims linked by `CONFLICTS_WITH`;
  unreadable or missing sources become `EvidenceGap`s.
- **Foundation roots need evidence.** A model with no declared parent is not assumed to be trained from scratch: an
  accepted `FoundationClaim` (an organization attestation, or under one policy the publisher's own pinned documentation)
  is required, or the verdict is `UNKNOWN`.

Full schema, identifiers, invariants and queries: [docs/GRAPH_SCHEMA.md](docs/GRAPH_SCHEMA.md).

## Data and evidence provenance

| Location | Contents |
|---|---|
| [`data/modelveto.rl`](data/modelveto.rl) | Canonical Relate store: 253 pinned model revisions, 39 GGUF artifacts, 6,027 evidence records, 470 license / 438 ancestry / 25 foundation claims, 292 `DERIVED_FROM` edges, 164 evidence gaps |
| [`data/modelveto.manifest.json`](data/modelveto.manifest.json) | How the store was built, its counts and logical snapshot hash `f3f5580d…` |
| [`data/evidence/canonical/`](data/evidence/canonical/) | The redistributable evidence snapshot the store is rebuilt from |
| [`data/evidence/publisher-origin/`](data/evidence/publisher-origin/) | Reviewed publisher declarations, rejected candidates with reasons, captured records |
| [`data/policies/`](data/policies/) | Policies as YAML: `strict-permissive`, `publisher-documented-origin`, `acme-illustrative-strict` |
| [`data/manifests/`](data/manifests/) | Six illustrative application manifests (synthetic wiring, real model evidence) |
| [`data/certificates/`](data/certificates/) | Committed certificates (real and illustrative) |

All model facts come from **public Hugging Face metadata pinned to commit SHAs** (model cards, Hub API fields, config
files, license file hashes), **GGUF headers read with HTTP range requests** (no weights downloaded, no repository code
executed), and reviewed **publisher documentation** quoted by verbatim excerpt plus content hash. Full license texts
are withheld from the committed data (URL and hash kept). Fetched content is always treated as data, never as
instructions.

**Verdicts on the canonical store (every revision evaluated):**

| Policy | PASS | BLOCK | UNKNOWN |
|---|---|---|---|
| `strict-permissive@1`: org attestations only | 0 | 66 | 187 |
| `publisher-documented-origin@1`: also accepts publisher-declared pretraining | 41 | 66 | 146 |

Strict-permissive approves nothing because the real data contains no genuine organization attestations, and it says so.
The publisher-documented-origin roots were reviewed against the pinned cards; weaker or contradicted declarations were
downgraded or withdrawn ([MODEL_COVERAGE_REPORT.md](MODEL_COVERAGE_REPORT.md) §0).

## Quick start

Prerequisites: Git, [uv](https://docs.astral.sh/uv/) (installs Python 3.12 from `backend/uv.lock`), Node.js ≥ 22.
The Relate CLI is optional; the backend uses the `relate-db` Python package. Set `DO_NOT_TRACK=1` to disable Relate's
anonymous CLI telemetry.

```bash
git clone https://github.com/PURVIK-31/modelveto-relate.git && cd modelveto-relate

# Backend: API on http://localhost:8000 with the six demo applications loaded
cd backend
uv sync
MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml,data/manifests/edge-summarizer.yaml,data/manifests/workstation-copilot.yaml,data/manifests/research-notebook.yaml,data/manifests/support-server.yaml,data/manifests/visual-qa.yaml \
  uv run uvicorn app.api.main:app --port 8000

# Frontend (second terminal): UI on http://localhost:5173, proxies /api to :8000
cd frontend && npm ci && npm run dev
```

In the UI choose **Live API**, pick the *Demo app* example, select `publisher-documented-origin`, and step through
Audit → Explain → Replace → Verify.

### Three ways to use it

```bash
cd backend
# CLI: audit one pinned model against the canonical store
uv run python -m app.cli audit hf:DoeyLLM/OneLLM-Doey-V1-Llama-3.2-1B-it-Q8_0-GGUF@a943905f9d0fe4bb21beaca5702b9e75cd9e16ba \
  --store ../data/modelveto.rl --policy publisher-documented-origin
# CLI gate for a repository: exit 0 PASS, 10 BLOCK, 11 UNKNOWN (for CI or agent hooks)
uv run python -m app.cli audit-repo ../examples/local-assistant --store ../data/modelveto.rl
# MCP: the full firewall workflow over a real stdio MCP session (audit, find, simulate, export, verify)
uv run python -m app.mcp.demo
```

REST API reference: [docs/API_CONTRACT.md](docs/API_CONTRACT.md). MCP and CLI details: [backend/README.md](backend/README.md).

## Reproduce and verify

```bash
cd backend
uv run pytest -q                       # backend suite, offline (network tests deselected)
uv run ruff check .

# Rebuild the canonical store offline from the committed evidence snapshot and check its logical hash
uv run python -m app.evidence.corpus --store ../.tmp/rebuilt.rl --force \
  --evidence-snapshot ../data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json
uv run python -m app.graph.snapshot ../.tmp/rebuilt.rl      # f3f5580d016b7f87a0bfba17ff57eca9b866a1455aeacebdd0443a349c25af39

# Verify a committed certificate offline (integrity + independent recomputation), then replay it natively
uv run python -m app.cli verify ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin
uv run python -m app.cli replay ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin --store ../.tmp/replay.rl
# Optional, network: re-fetch every pinned source and compare hashes
uv run python -m app.cli verify ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin --refetch

cd ../tools/gguf-reader && npm ci && node --test               # GGUF bridge
cd ../../frontend && npm ci && npm run lint && npm test && npm run build
npm run test:browser                                         # Relate WASM + UI in Chromium
npm run test:e2e                                             # live FastAPI (public mode) + UI on the canonical store
```

Results on the submitted commit (Windows 11): backend **310 passed, 1 skipped** (symlink permission), ruff clean;
GGUF bridge **17/17**; frontend lint clean, **30/30** unit tests, build OK; browser WASM and real-store E2E **PASS**;
all **8** committed certificates **VERIFIED** offline and **REPRODUCED** by native replay; offline rebuild matches the
committed store's logical snapshot. Evaluation details: [docs/EVALUATION.md](docs/EVALUATION.md).

Pinned versions: Relate / `relate-db` 1.5.0 · Python 3.12 (`backend/uv.lock`) · FastAPI 0.165.2 · `mcp` 2.3.0 ·
React 19.3.1 · Vite 8 · `@relate/relate-wasm` 1.5.0 · `@huggingface/gguf` 0.4.6 (`package-lock.json` files).

## Architecture

```
Hugging Face (pinned SHAs) ──► ingestion + GGUF range reads (Node bridge)
                                   │  immutable SourceEvidence
                                   ▼
                      reconciliation: claims, conflicts, gaps
                                   │
                                   ▼
             Relate store data/modelveto.rl  ◄──── Relate WASM in the browser
                                   │  Cypher closures / impact
                                   ▼
        deterministic policy engine (PASS / BLOCK / UNKNOWN)
                                   │
        replacement search ──► rollback-only transaction simulation
                                   │
                                   ▼
          certificate export ──► offline verifier / native replay
                                   │
                    REST API · MCP server · CLI · React UI
```

Details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [policy semantics](docs/POLICY_SPEC.md) ·
[certificate format](docs/CERTIFICATE_SPEC.md) · [deployment](docs/DEPLOYMENT.md).

The hosted API is a hardened Docker image on Render (public mode: per-client rate limits that ignore spoofed forwarding
headers, in-flight limits and deadlines, bounded certificate storage, exact CORS origins, scrubbed errors); the
frontend is on Vercel.

## Limitations (read before relying on a verdict)

- ModelVeto is **policy decision support**. It is not legal advice, not authenticated training provenance, and not a
  guarantee that a replacement behaves like the original. Compatibility means declared-requirement fit only.
- A licensing-metadata mismatch is a policy finding, never proof of wrongdoing.
- Publisher documentation is publisher-declared evidence, not an independent guarantee. The strict policy accepts only
  organization attestations, and the real data contains none.
- Certificates are unsigned: they prove integrity and recomputability of the listed evidence, not that no source was
  omitted.
- Dataset terms, tokenizer provenance and model-generated training data are out of scope.
- The 253-revision catalog is targeted, not representative of Hugging Face; 146 revisions remain `UNKNOWN` under the
  publisher policy. The six application manifests are illustrative wiring over real model evidence.
- The `acme-illustrative-strict` policy uses a **fictional** organization registry to demonstrate the attestation
  workflow. It is opt-in, labelled ILLUSTRATIVE everywhere, applied only inside rolled-back transactions, and cannot
  affect the genuine policies.

## Repository map

| Path | Contents |
|---|---|
| `backend/` | Python/FastAPI backend: Relate adapter, reconciliation, policy engine, simulation, certificates, REST, MCP, CLI, scanner |
| `tools/gguf-reader/` | Node GGUF header bridge (`@huggingface/gguf`) |
| `frontend/` | React/TypeScript/Vite UI, Cytoscape lineage graph, Relate WASM workbench, Playwright browser tests |
| `data/` | Canonical store, evidence, policies, manifests, certificates, evaluation results |
| `docs/` | Architecture, schema, policy, certificate and API specs, evaluation, deployment, AI usage |
| `tests/evaluation/` | Prelabelled evaluation cases and frozen MVP evaluation receipts |
| `AGENTS.md`, `collaboration/` | How the AI coding agents were coordinated: task board, decisions, verified findings, handoffs |

## How it was built (AI usage disclosure)

ModelVeto was built during the hackathon by the project owner directing three AI coding agents in separate Git
worktrees: Claude Code (architecture, backend, integration), OpenAI Codex (ingestion, evidence, evaluation) and Google
Antigravity (frontend, browser tests). The coordination files are kept in the repo on purpose:
[AGENTS.md](AGENTS.md) and [collaboration/](collaboration/) (decisions, task board, handoffs). There is **no AI at
runtime**: verdicts, replacement search and certificate verification are deterministic. Full disclosure:
[docs/AI_USAGE.md](docs/AI_USAGE.md).

## License

MIT, see [LICENSE](LICENSE). Third-party components and data terms: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
Model cards and papers quoted as evidence remain under their authors' terms. Relate is a product of Neo4j, Inc.;
the vendored Relate agent skill keeps its Apache-2.0 license and notice.
