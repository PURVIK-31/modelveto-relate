# Feasibility Sprint (MV-032)

Goal: prove a minimal real vertical slice **before** building the full frontend. Targets are targets, not achievements.
Status legend: ✅ verified · 🟡 partially verified (scratch/smoke only) · ⬜ not started.

| # | Objective | Status (2026-12-06) | Evidence / notes |
|---|---|---|---|
| F1 | Relate installed, `.rl` persist/reopen, multi-hop query, rollback | ✅ | `test_relate_capabilities.py`; real store `.tmp/real/modelveto-real.rl` persisted and reopened |
| F2 | Retrieve ~100–300 real public model records (pinned SHAs) | ✅ | 190 pinned public revisions (Codex MV-004/005, `data/evidence/feasibility-2026-12-06.json`) |
| F3 | Inspect 10–20 GGUF artifacts without downloading weights | ✅ | 17 distinct GGUF headers, 206 + Content-Range enforced, no weights downloaded (Codex MV-006) |
| F4 | Identify and manually validate several evidence cases | 🟡 | Codex cases re-validated live by the coordinator: 35/35 checks (`app.evidence.refetch`); human validation pending (MV-021) |
| F5 | Persist the real graph in Relate | ✅ | MV-007 real store: 190 revisions, 17 artifacts, 3,948 evidence, 335 license / 360 ancestry claims, 206 DERIVED_FROM, 140 gaps; invariants I1–I10 clean |
| F6 | Real multi-hop ancestry queries on real data | ✅ | Q_ANCESTRY_V1 on real data, e.g. lemuralabs Gemma GGUF → google/gemma-2-2b-it → google/gemma-2-2b (2 hops) |
| F7 | ≥ 1 deterministic policy verdict on real evidence | ✅ | Doey V1/ChatQA GGUF BLOCK (Meta llama3.2 upstream, 2 routes); Unsloth DeepSeek-Llama UNKNOWN (card llama3.1 vs header mit) |
| F8 | One candidate replacement simulated in a native transaction | ✅ | Real slot swap Doey → Qwen2.5-Coder-1.5B-Instruct-GGUF in a native transaction: BLOCK → UNKNOWN (no real candidate can PASS: B-004) |
| F9 | Rollback verified (logical before/during/after) | ✅ | Logical snapshots before == after ≠ during on the real store; store unchanged after reopen |
| F10 | Export + independently replay one bundle | ✅ | Real audit + simulation bundles VERIFIED offline and REPRODUCED by native replay (`app.cli replay`) |

## Gate review — 2026-12-06 (coordinator; owner decision pending)
Result: **feasible on real data** for F1–F3 and F5–F10; F4 awaits human validation. The one functional limit is
policy-level: under `strict-permissive`, no real model can PASS because no real foundation root carries accepted
`org_attestation` evidence (B-004), and some candidate chains end at ancestors outside Codex's 200-lookup crawl budget
(B-008). Both are evidence gaps reported honestly as UNKNOWN, not engine failures.

## Corpus selection plan (MV-004)
Seed deliberately (record criteria, fetch time, counts, missingness; never extrapolate to the whole Hub):
- Foundation families: Llama (gated — record as gated/unavailable, do not bypass), Gemma, Qwen, Mistral/permissive
  (Apache/MIT), Phi.
- Derivatives: fine-tunes, LoRA adapters (`adapter_config.json` `base_model_name_or_path`), merges (multi-parent
  `base_model` lists), quantized GGUF repos (TheBloke / bartowski / official `-GGUF` repos).
- Start 100–300 records; expand to 300–1,000 only if the core works; 5k–10k is out of scope unless everything else is done.

## Gate (decide on evening of Dec 7 IST, latest Dec 8 morning)
- **Pass:** F1–F7 verified with real data and F8–F9 on real data.
- **Header evidence scarce:** narrow to declared card/adapter/config ancestry + artifact-format evidence + honest gaps;
  card-vs-header contradiction becomes optional, not the headline.
- **Neither a credible real finding nor native replay works:** stop and report to the human before any fallback.
  Do not switch projects.

## Known risks
| Risk | Likelihood | Mitigation |
|---|---|---|
| Few GGUF headers carry license/base_model keys | High (1/1 sample lacked them) | Lead demo with ancestry-based finding; headers as corroborating/absent evidence |
| Gated foundation repos (Llama, Gemma) block evidence fetch | High | Record `gated` gaps honestly; use publicly readable cards/configs where allowed; never bypass gating |
| HF rate limits during crawl | Medium | Cache, backoff on 429, bounded concurrency, optional token |
| Large tokenizer headers exceed byte cap | Medium | Cap configurable; record `byte_cap_exceeded` as gap |
| `.rl` single-writer contention between API/CLI/MCP | Medium | Single owner thread; scratch copies via `relate clone` |
