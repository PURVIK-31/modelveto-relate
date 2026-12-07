# Handoff — Codex — MV-017 tracked frontend integration

- **Agent:** Codex
- **Branch:** `agent/codex-data`
- **Integration base:** `main@bbc9b16`
- **Date (IST):** 2026-12-06 22:05
- **Supersedes:** the patch-only landing proposals. The implementation now lives in the tracked frontend.

The owner requested applying the approved copper landing design to the real frontend. The root route now renders the off-white and copper landing, with a lazy Three.js diagram, automatic stage loop, floating captions, verified model-card links, and keyboard and touch controls. The `/app` workspace continues to use its existing route and backend. The frontend declares pinned Manrope and Three.js dependencies and ships their license texts. The new `npm run test:landing` writes screenshots under the ignored `frontend/test-results/screenshots/` folder.

The branch was synchronized with the local integration base before applying the design. The frontend owner and integration coordinator can review or integrate the feature commit directly. The local production build at `http://127.0.0.1:62267/` was built from the tracked checkout.

## Verification

From `frontend`, `npm ci --no-audit --no-fund`, `npm run lint`, `npm test` (18 tests), `npm run build`, `npm run test:landing` (five viewport widths, wraparound, manual selection, touch swipe and no-WebGL/reduced-motion fallback) and `npm run test:browser` passed. Vite's size warning includes the separate, lazily loaded Three.js scene at approximately 144 kB gzip.

`npm run test:e2e` passed with the canonical real store, FastAPI in public working-copy mode, Vite and Chromium. No hosted deployment was performed.
