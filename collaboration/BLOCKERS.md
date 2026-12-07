# Blockers

Open problems only. Close a blocker only after verification (record how). Fields: ID · opened · owner · status
(OPEN | MITIGATED | CLOSED) · impact · repro · next action.

---
### B-001 — Global Relate skill installation needs owner decision
Opened 2026-12-06 · Owner: human · Status MITIGATED
Impact: low. `relate skill install --agent <claude-code|codex|antigravity>` writes to home directories (global config).
Mitigation: bundle vendored project-scoped (D-010), which all three agents read.
Next action (optional, owner): run the three commands in STATE.md "Owner actions" if global copies are wanted.

### B-002 — Repository license and project name not yet confirmed
Opened 2026-12-06 · Owner: human · Status CLOSED 2026-12-06 (owner approved MIT and the ModelVeto name; D-019, D-023)
Impact: blocks publishing only. MIT proposed (D-019); "ModelVeto" name availability unchecked.
Next action: owner confirms license; MV-023 checks name before publishing.

### B-003 — Real-data feasibility unproven
Opened 2026-12-06 · Owner: Claude (coordination), Codex (data) · Status MITIGATED 2026-12-06 (real store, real verdicts,
real simulation and certificates; see docs/FEASIBILITY.md gate review; human validation of MV-021 pending)
Impact: high (gate). Only one real GGUF header read so far; it lacked license/base_model keys. No real corpus yet.
Next action: MV-004/005/006 then MV-032 gate review (target: Dec 7 evening IST).

### B-004 — Source of foundation-root attestations for real models
Opened 2026-12-06 · Owner: human (decision), Claude (implementation) · Status **RESOLVED (D-028)**
Resolved by owner direction: publisher-documented origin is accepted under the separately named, versioned
`policy:publisher-documented-origin@1` with a general rule (POLICY_SPEC §4.3); strict-permissive is unchanged and still
has no organization attestations (real roots stay UNKNOWN there). Real result: Doey → SmolLM2-135M-Instruct-GGUF is
BLOCK → PASS under the publisher policy. Residual: owner manual validation of the reviewed declarations (B-009).

### B-005 — Codex evidence ids predate the canonical contract
Opened 2026-12-06 · Owner: Codex · Status **CLOSED** (Codex `244c7dc`: `records.py` uses `new_evidence_record`)

### B-006 — Frontend TypeScript contracts lag the API contract
Opened 2026-12-06 · Owner: Antigravity · Status CLOSED 2026-12-06 (Antigravity `4d81b03` adopted all mv-api/0.3
additions; only the new `rate_limited` code is pending in KNOWN_PENDING)
Frontend now mirrors mv-api/0.2 (Antigravity `bf46802`, `f8b0212`) and the live REST integration passes E2E.
mv-api/0.3 additions not yet adopted are listed exactly in `backend/tests/api/test_frontend_contract.py::KNOWN_PENDING`
(publisher_documentation, MALFORMED, payload_too_large, FoundationClaim.assertion/binding, VerificationResult.modes/
refetch, HealthResponse.working_copy/public_mode). Next action: adopt them and shrink KNOWN_PENDING.

### B-007 — GGUF bridge reports a missing Node install as `parse_error`
Opened 2026-12-06 · Owner: Codex · Status **CLOSED** (Codex `121b563`: reader unavailability reported separately)

### B-008 — Candidate ancestry beyond the crawl budget
Opened 2026-12-06 · Owner: Codex · Status MITIGATED
Demo candidate chains are complete: SmolLM2 chains captured (replacement snapshot) and Qwen/Qwen2.5-0.5B and
OpenGVLab/InternViT-300M-448px merged from Codex's public pack into the canonical store, so Qwen2.5-0.5B-Instruct-GGUF
now resolves to its root (UNKNOWN UNDECLARED_ROOT instead of UNRESOLVED_PARENT). Catalog frontiers (expansion
snapshot, 565 pins) remain outside the canonical store (MV-026).

### B-009 — Manual validation of the pinned real-world evidence (feasibility approval condition)
Opened 2026-12-06 · Owner: human · Status OPEN
Impact: high for claims made in the submission. The gate (D-027) is approved subject to manual validation of: the
Doey/Meta, Unsloth and Gemma findings (MV-021 prelabels, `tests/evaluation/`), the reviewed SmolLM2 publisher
declarations (`data/evidence/publisher-origin/declarations.yaml`), and the demo candidate fit. Next action: owner
reviews and records the outcome (accept / correct) in a handoff; the coordinator updates labels and data.

### B-010 — Live browser E2E runs only against the synthetic demo store
Opened 2026-12-06 · Owner: Antigravity · Status CLOSED 2026-12-06 (Antigravity `4d81b03`: E2E runs on the canonical
real store in public mode, cross-platform Python, screenshots under gitignored test-results/; verified on main after
the hardening merge)
Impact: low. `npm run test:e2e` passes against `.tmp/demo.rl` (synthetic). The REST workflow on the canonical real store
is verified by the backend (in-process client) and `python -m app.mcp.demo`. Next action: parameterize the E2E store
(e.g. `MODELVETO_STORE` + `MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml`) and assert the real
Doey BLOCK → SmolLM2-135M PASS path under `policy:publisher-documented-origin@1`. Also (M-033): create `.tmp/demo.rl`
in the script or document it, support a non-Windows venv path, and avoid rewriting committed screenshots.

### B-011 — Pre-public cleanup (repository is private; do not publish before this)
Opened 2026-12-06 · Owner: human decision · Status OPEN (current files fixed; history pending)
Current-file items fixed 2026-12-06 (`046f640`, `78116ed`): workspace paths, cross-platform commands, Llama 3.2 license
excerpt withheld, Relate skill LICENSE + NOTICE, THIRD_PARTY_NOTICES.md, public API rate/concurrency/export limits.
Remaining: historical items H-1 (user-profile path in old STATE.md, 26 commits), H-2 (workspace paths, all commits),
H-3 (license excerpt, 31 commits), H-4 (commit author e-mail) — see `docs/PUBLICATION_REVIEW.md` (options: keep
private / publish a clean squashed snapshot (recommended) / rewrite history). Next action: owner decides before any
visibility change.

### B-012 — Hosting needs owner account authorization
Opened 2026-12-06 · Owner: human · Status PARTLY RESOLVED: backend live at https://modelveto-api.onrender.com (free,
hosted check ALL PASS at `da35caf`); frontend https://modelveto.vercel.app is built without `VITE_API_BASE_URL`
(bundle calls `/api` on Vercel) — owner sets it in Vercel and redeploys; then the hosted UI check and deployment tag.
Impact: blocks the hosted deployment and the deployment checkpoint tag. The Render Blueprint and the Vercel project
must be connected to the private repository from the owner's accounts (free plans). Exact steps: `docs/DEPLOYMENT.md`
"Owner steps". Next action: owner connects Vercel then Render and shares both URLs; coordinator runs
`scripts/check_deployment.py --hosted` and the UI flow, then tags.
