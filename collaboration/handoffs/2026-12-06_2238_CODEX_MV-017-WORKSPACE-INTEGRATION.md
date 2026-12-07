# Handoff — Codex — MV-017 workspace integration

- **Date (IST):** 2026-12-06 22:38
- **Integration branch:** `codex/copper-workspace-integration`
- **Base:** GitHub `main@fe3933d`

The owner requested frontend-to-backend verification and merge. The workspace styling is scoped to the frontend. The integration check also found that the demo project is synthetic wiring over a real pinned model. The workspace now labels those separately using the existing API fields.

The hosted project request under `policy:strict-permissive@1` returned HTTP 200 with the Vercel CORS origin, a BLOCK verdict, and the pinned Doey model. The response had `synthetic: true` for the illustrative project and `synthetic: false` for the slot audit. This matches the checked-in demo manifest. All 40 API tests passed against a scratch store. No API contract or runtime behavior changed.

On the final revision, frontend lint, all 18 unit tests, the production build, and the canonical real-store browser workflow passed. The browser checks explicitly assert the provenance label, complete Audit → Explain → Replace → Verify, and check the mobile decision and next action. The Chromium WASM/UI and landing browser checks passed on the same workspace design before the audit-only provenance text was added.

The separate MV-026 coverage proposal remains on `agent/claude-model-coverage`. It also edits the workspace, so reconcile those surfaces if its catalog changes are integrated later.
