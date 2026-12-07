# Handoff — Codex — MV-017 frontend API integration

- **Date (IST):** 2026-12-06 22:12
- **Integration branch:** `codex/copper-landing-integration` based on `bbc9b16`
- **Scope:** owner-authorized landing-page merge. Includes the tested copper landing and removal of an obsolete API-test exception. The model coverage branch and its new store were kept separate.

## API checks before push

- `npm run build` and `npm run test:e2e` passed on the exact landing implementation against the canonical 196-revision store, public-mode FastAPI working copy, Vite and Chromium.
- `python -m pytest -q tests/api --basetemp=../.tmp/api-copper-integration` passed all 40 API tests. Before the test correction, the contract check explicitly reported that both frontend and backend already include `rate_limited`. Its previous pending exception has been retired. No API schema or runtime behavior changed.
- The hosted Vercel workspace asset specifies `https://modelveto-api.onrender.com/api`. Render reported healthy real corpus, engine 0.3.0, Relate 1.5.0, public mode and working copy. CORS for `https://modelveto.vercel.app` and the audit POST preflight returned HTTP 200.
- A live `POST /api/audit/model` under `policy:strict-permissive@1` returned BLOCK for the landing’s pinned Doey GGUF and contained both displayed ancestor pins plus 12 evidence IDs.

## Coordination

The separately proposed MV-026 coverage branch also modifies `frontend/src/components/Landing.tsx`. When that branch is reviewed and integrated, retain the copper landing and revalidate any catalog figures against the store that will actually serve them.
