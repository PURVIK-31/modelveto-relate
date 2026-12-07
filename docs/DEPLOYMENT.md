# Deployment (hosted preview)

Status 2026-12-06: the API image is hardened and verified locally under the free-instance memory limit. **Nothing is
deployed yet**: Render and Vercel need the owner's account authorization (steps below). No paid service is used.

## Topology
```
Browser ──► Vercel (static React/Vite build, frontend/)  ──HTTPS──►  Render web service (Docker, FastAPI + relate-db)
                                                                     serves a private copy of data/modelveto.rl
```
The frontend's offline modes (Relate WASM evidence workbench, offline certificate checks) work without the API.

## Backend image: what is verified (linux/x86_64, Docker 29.6.1, `--memory 512m --memory-swap 512m`)
| Check | Result |
|---|---|
| Image | 118 MB; `python:3.12-slim` + uv 0.12.5, `uv sync --frozen --no-dev`; non-root uid 10001; `data/` read-only; no caches, credentials or developer paths |
| Startup without `MODELVETO_CORS_ORIGINS` | refuses to start (`RuntimeError`), by design |
| Native Relate + canonical store | `/api/health`: Relate 1.5.0, corpus `real`, 196 revisions, 4,534 evidence, working copy, public mode |
| Store isolation | the service serves a private copy under `.tmp/work`; the canonical store hash is unchanged (`84a19c8a…`) after every run |
| Real policy outcomes | publisher-documented-origin@1: project BLOCK → #1 SmolLM2-135M PASS → simulate BLOCK → PASS, rollback restored → export → verify VERIFIED. strict-permissive@1: BLOCK → UNKNOWN, VERIFIED |
| Input bounds | 70 KB body → 413; verify `""`, `../../data`, `/etc`, `C:/Windows`, unknown name → 422; unknown field `cypher` → 422; 404s carry no paths |
| CORS | allowed origin answered; other origins get no `Access-Control-Allow-Origin` |
| Rate limit | 25 requests with varying spoofed X-Forwarded-For prefixes from one client: 20 × 200 then 429 + `Retry-After`; health never limited |
| Concurrency | 40 simultaneous expensive requests → 6 × 200, 34 × 503 `store_busy` (gate 4), no 500; healthy afterwards |
| Certificate retention | repeated exports deduplicated; count cap evicts oldest (12 exports, cap 5 → 7 × 422, 5 × 200); TTL sweep removes expired bundles |
| Working-copy cleanup | graceful restart removes the previous copy (one copy present) |
| Memory | idle 68 MiB; 60 s soak with 8 clients (≈139 req/s) 117–132 MiB, no 500s; certificate dir stayed at one bundle (744 KB) |
| Backend suite in the image | 259 passed (deployment env vars unset, M-032) |

Public-mode limits are listed in API_CONTRACT §4.1 and defined in `backend/app/api/limits.py`.

## Owner steps (account authorization; free plans only)
Order matters because the API only accepts the exact frontend origin.

1. **Vercel (frontend first, to get its URL).** At vercel.com, sign in with GitHub, then Add New → Project → import
   `PURVIK-31/modelveto`. Grant the Vercel GitHub app access to this private repository only. Settings: Root Directory
   `frontend`, Framework Preset **Vite**, Install `npm ci`, Build `npm run build`, Output `dist`. Hobby (free) plan.
   Deploy, then note the production URL, e.g. `https://modelveto-xxxx.vercel.app`.
2. **Render (API).** At dashboard.render.com, sign in with GitHub, then New → Blueprint → connect `PURVIK-31/modelveto`
   (grant the Render GitHub app access to this repository only), branch `main`. Render reads `render.yaml`, which sets
   `MODELVETO_CORS_ORIGINS=https://modelveto.vercel.app` (change it there if the frontend origin changes). Confirm the instance type is
   **Free**, then Apply. Wait for the deploy, then open `https://modelveto-api.onrender.com/api/health` (the exact host
   is shown in the dashboard).
3. **Connect them.** In Vercel → Project → Settings → Environment Variables, add
   `VITE_API_BASE_URL=https://<render-host>/api` (Production and Preview), then redeploy (Vite compiles it in at build
   time).
4. Tell the coordinator both URLs. The coordinator then runs the hosted real-data checks
   (`python -I scripts/check_deployment.py <render-url>/api --origin <vercel-url> --hosted` plus the UI flow), verifies that spoofed forwarding
   headers cannot bypass the rate limit behind Render's proxy, and tags the deployment checkpoint only if everything
   passes.

Alternative for step 1: `npm i -g vercel`, `vercel login` (browser), after which the coordinator can link and deploy
from the CLI.

Free-instance behaviour: Render free services sleep when idle (cold start ≈ tens of seconds) and have an ephemeral
filesystem, so exported certificates and working copies vanish on restart. The canonical store ships inside the image.

## Render proxy chain (measured 2026-12-06, temporary off-by-default diagnostic, since removed)
Render's edge appends three X-Forwarded-For entries after anything the client sends: the client address as seen by
Cloudflare, a Cloudflare edge address, then a Render-internal load-balancer address; the app's TCP peer is a local
proxy (127.0.0.1). With 0, 1 or 2 client-written entries the third entry from the right was always the real client
(matching `CF-Connecting-IP`). Hence `MODELVETO_TRUSTED_PROXY_HOPS=3`. With the earlier value 1 the key was the varying
internal address, so the per-client limit never triggered (the global limit still applied). If Render changes its
proxy chain, re-measure before changing the value; a value that is too large would let clients choose their key.

## Public-deployment rules in force
See API_CONTRACT §4.1: explicit CORS; 64 KiB bodies; per-client and global rate limits that do not trust
client-written forwarding headers; in-flight gate and execution deadline; bounded, deduplicated, expiring
certificates; byte-capped verification off the event loop; scrubbed error messages; no Cypher, query,
filesystem-browsing or source-fetching endpoint (`verify` over REST is offline). MCP and CLI are local tools and are
not deployed.

## Remaining limitations
- The execution deadline returns 503 to the client, but cannot interrupt a running Relate query. Its gate slot stays held until the query finishes, so a client cannot pile up timed-out work.
- Limits are per process (single free instance). Several instances would need a shared store for limits; not
  planned.
- Hosted end-to-end check (Vercel → Render) and real-store browser E2E (B-010) are pending.
