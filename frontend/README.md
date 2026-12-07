<img src="public/brand/modelveto-logo.png" alt="ModelVeto" width="360">

# ModelVeto Frontend (MV-016 / MV-017 / MV-018 / MV-027 / MV-028)

Evidence investigation workspace built around the locked workflow:
**AUDIT → EXPLAIN → REPLACE → VERIFY**.

## Stack (exact pinned versions in `package.json`)
- React `19.3.1` + TypeScript `6.0.3` + Vite `8.4.1`
- Tailwind CSS `4.3.5` (`@tailwindcss/vite`)
- Cytoscape.js `3.35.0` + `lucide-react` `1.88.0`
- Vitest `5.1.2` + Testing Library + ESLint `10.16.0`
- `@relate/relate-wasm` `1.5.0` + Playwright `1.65.2` (Chromium browser verification)
- Three.js `0.187.0` for the landing-page lineage scene

## Commands
```sh
cd frontend
npm install
npm run lint
npm test
npm run build
npm run test:browser     # offline vite preview + Chromium WASM verification
npm run test:landing     # landing-page stage loop, keyboard input, touch swipe, WebGL fallback
npm run test:e2e         # live FastAPI + Vite + Chromium E2E (canonical real store)
```

Browser tests pick free ports at run time and stop every process they start (including process trees
on Windows). To pin ports, set `MODELVETO_BROWSER_TEST_PORT` (WASM/UI test) or `MODELVETO_E2E_API_PORT` /
`MODELVETO_E2E_WEB_PORT` (live E2E). They run alongside a developer server; Vite's single-server lock is
bypassed only for these isolated test servers. Screenshots of all four stages (desktop 1440 and mobile 390)
are written to `test-results/screenshots/` (gitignored).

## Hosted Deployment Architecture (Vercel + Render)
- **Frontend (Vercel static):** Root directory `frontend/`, build `npm run build`, output `dist/`, `vercel.json` configured with `application/wasm` MIME type and SPA rewrites. Set `VITE_API_BASE_URL=https://<your-render-service>.onrender.com/api`.
- **Backend (Render Docker / Python 3.12):** Run `uvicorn app.api.main:app --host 0.0.0.0 --port $PORT` with:
  - `MODELVETO_STORE=/app/data/modelveto.rl`
  - `MODELVETO_WORKING_COPY=1`
  - `MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml`
  - `MODELVETO_PUBLIC=1` (hides local paths, caps request bodies at 256 KiB)
  - `MODELVETO_CORS_ORIGINS=https://<your-vercel-app>.vercel.app`
  - `DO_NOT_TRACK=1`
  - Health check: `GET /api/health`
- **Cold start:** on load, Live API mode health-checks the backend with bounded retries (about 56 s in total, honouring `Retry-After`) and shows "Starting the backend". The offline real-evidence explorer is one click away throughout. After the last attempt, it shows the error with a Reconnect action.
- **Rate limits:** a 429/503 on an action shows a "busy" message and a `Retry in Ns` countdown taken from `Retry-After`. Audits, simulations and certificate exports are never retried automatically.
- **Offline fallback:** If the hosted API is sleeping or unreachable, Real evidence mode still offers graph inspection and multi-hop Cypher in Relate WASM, without fabricating policy verdicts.
