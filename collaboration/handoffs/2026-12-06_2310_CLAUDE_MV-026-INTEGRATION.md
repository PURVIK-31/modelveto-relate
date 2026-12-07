# Handoff — Claude Code — MV-026 integration, evidence review and redeploy

- **Branch/commits:** `agent/claude-model-coverage` `16b7563` → merged into `main` `3be88cd` (--no-ff); pushed, remote SHAs verified.
- **Evidence review:** 23/23 pinned READMEs re-fetched (hashes match), read in full. Qwen2.5 ×4 and Mistral-7B-v0.1
  reclassified `training_mentioned` (no token budget or data mixture); Phi-3-mini-4k-instruct and Phi-3.5-mini-instruct
  withdrawn (release notes describe updates over earlier instruction-tuned releases). Publisher PASS 80 → 41.
- **Regenerated:** records (offline from verified bytes), canonical snapshot + store (`f3f5580d…`), manifest, 5 real
  scenario certificates + ACME demo certificate, scenarios/comparison JSON, preset descriptions.
- **New tests:** `backend/tests/realdata/test_policy_isolation_review.py` (ACME isolation on the real store + public API);
  updated `test_model_coverage.py`; E2E 390 px badge-clipping check; candidate grouping by verdict only.
- **UI:** REPLACE rows stack on phones (no badge clipping); policy comparison moved below the audit verdict (mobile next
  action stays in the first viewport); ILLUSTRATIVE banner stays on top.
- **Deploy:** Render live on `3be88cd`, hosted checks ALL PASS; Vercel production on `3be88cd`.
- **Blocker for owner:** set the Render env var `MODELVETO_MANIFESTS` to the six-manifest value in `render.yaml` and
  redeploy (the agent was not permitted to use the stored Render API key). Then rerun the six hosted scenarios.
- **Proposed:** MV-026 → DONE after B-009 owner validation; D-035/D-036 accepted as implemented; freeze recorded in STATE.
