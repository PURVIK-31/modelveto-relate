# Handoff — Claude Code — MV-026 (model coverage and replacement intelligence)

- **Agent:** Claude Code (with Sonnet ×3 / Haiku ×1 research and UI subagents; all output re-reviewed by the coordinator)
- **Task ID(s):** MV-026 (expanded catalog), MV-017 (replacement UI evidence presentation), MV-021 (declarations, pending owner)
- **Branch:** agent/claude-model-coverage
- **Worktree:** ../worktrees/claude-model-coverage
- **Starting commit:** bbc9b16 (main)
- **Ending commit:** see `git log` on the pushed branch (this handoff is in the final commit)
- **Date/time (IST):** 2026-12-06 22:30

## Objective
Raise the number and diversity of genuinely policy-compatible models without weakening any policy; add a separate,
opt-in illustrative organization registry; make replacement results explain themselves; prove several real scenarios.

## Actual changes
- 68 pinned revisions captured live (bounded: 361 Hub requests, 21 GGUF header range reads, no weights) and merged as new
  repositories; 3 GGUF artifacts added to identical existing revisions.
- 23 new reviewed publisher-origin declarations (25 roots total); 8 candidates rejected with reasons (`rejected.yaml`).
- Canonical store rebuilt offline: 253 revisions / 39 artifacts / 6,029 evidence / 27 foundation claims / 292
  DERIVED_FROM; logical `22266d6e4905873e54a8a8b30af5e0b159e38f206c2e9aa12e678666eb91510b`.
- publisher-documented-origin PASS 6 → 80 (2 → 24 roots, 2 → 22 GGUF); strict-permissive unchanged (0 PASS).
- Illustrative ACME registry + `policy:acme-illustrative-strict@1`, applied only in rolled-back transactions.
- Candidate search: no metadata pre-filter, `status` / `failed_constraints` / size fields, footprint ranking.
- Six illustrative application scenarios over real evidence; 5 BLOCK/UNKNOWN → PASS with VERIFIED + REPRODUCED
  certificates; visual-qa honestly has no compliant replacement.
- UI: grouped candidates, exact no-compliant state, policy comparison from each policy's rule, evidence-source labels,
  illustrative banner, filters, new presets, landing figures.
- Full report: `MODEL_COVERAGE_REPORT.md`.

## Files created / modified (main ones)
- `backend/app/evidence/{org_registry,coverage,compare}.py`, `backend/app/policy/overlay.py`,
  `backend/app/simulation/scenarios.py` — new.
- `backend/app/policy/{engine,profile,service}.py`, `simulation/replace.py`, `certificates/export.py`,
  `contracts/models.py`, `api/operations.py`, `mcp/server.py`, `cli/__main__.py`, `evidence/{corpus,publisher}.py`.
- `data/evidence/publisher-origin/{declarations.yaml,rejected.yaml,records-2026-12-06-coverage.json}`,
  `data/evidence/model-coverage-2026-12-06.json`, `data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json`
  (old snapshot removed; recoverable at `bbc9b16`), `data/modelveto.rl`, `data/modelveto.manifest.json`.
- `data/org-registries/acme-illustrative.yaml`, `data/policies/acme-illustrative-strict.yaml`, `data/manifests/*.yaml` (5 new),
  `data/certificates/real/scenarios/*` (5), `data/certificates/illustrative/*` (1), `data/evaluation/model-coverage-2026-12-06/*`.
- `frontend/src/components/ReplacementPanels.tsx` (new), `WorkflowWorkspace.tsx`, `Landing.tsx`, `contracts/models.ts`,
  `data/storeRepos.ts` (regenerated), tests.
- `Dockerfile`, `render.yaml` (six manifests, org registries) — not deployed.
- Docs: `docs/POLICY_SPEC.md` (§4.3 addendum), `docs/API_CONTRACT.md` (additive fields), `docs/EVALUATION.md` §9,
  `backend/README.md`, `data/policies/README.md`, `MODEL_COVERAGE_REPORT.md`.

## Important decisions (proposed ADRs below)
- Illustrative registry isolated by construction (never committed to any store; rollback-only overlay) AND by engine
  scoping (registry-tagged attestations accepted only by the policy naming the registry).
- Registry evidence carries the corpus flag of the store it is overlaid on (stores never mix corpora); disclosure is the
  `ILLUSTRATIVE` tag, reason text, banners and the policy summary.
- Candidates are evaluated without a metadata pre-filter so near misses explain themselves; ranking adds footprint
  closeness. The demo slot's rank-1 PASS is now SmolLM2-1.7B-Instruct-GGUF (135M remains PASS; its MVP certificate stays).
- Engine version kept at 0.3.0: behavior for every untagged attestation (all existing bundles) is unchanged.

## Commands executed (key)
```
cd backend && uv run python ../.tmp/cov/capture.py ../.tmp/cov ../.tmp/cov/plan.json        # live bounded capture
uv run python -m app.evidence.publisher --declarations <new> --out ../data/evidence/publisher-origin/records-2026-12-06-coverage.json --max-requests 60
uv run python -m app.evidence.corpus --store ../.tmp/canon-new.rl --force --evidence-snapshot <old> --pack <pack> --records <records> --export-snapshot <new snapshot>
uv run python -m app.evidence.corpus --store ../data/modelveto.rl --force --evidence-snapshot ../data/evidence/canonical/modelveto-evidence-2026-12-06-coverage.json
uv run python -m app.simulation.scenarios ... --certs ../data/certificates/real/scenarios --cert-policy policy:publisher-documented-origin@1
uv run python -m app.evidence.compare --old ../.tmp/old.rl --new ../data/modelveto.rl --manifests ../data/manifests ...
uv run python -m app.cli verify ../data/certificates/real/scenarios/support-server--publisher-documented-origin --refetch
```

## Test results (actual)
| Command | Result |
|---|---|
| `cd backend && uv run pytest -q` (worktree and fresh clone) | 306 passed, 1 skipped (symlink permission), 2 network deselected |
| `uv run ruff check .` | All checks passed |
| `cd tools/gguf-reader && node --test` | 17 passed |
| `npm run lint` / `npm test` / `npm run build` | clean / 26 passed / OK (worktree and fresh clone) |
| `npm run test:browser` | PASS |
| `npm run test:e2e` (rebuilt canonical store, public mode) | PASS |
| Fresh clone: offline rebuild + `app.graph.snapshot` | `22266d6e…` (rebuild) == committed `.rl` |
| Fresh clone: `cli verify` on all 8 committed certificates | 8 × VERIFIED (7 PASS, 1 BLOCK) |
| Fresh clone: `cli replay` on the 6 new certificates | 6 × REPRODUCED |
| `cli verify --refetch` (support-server certificate) | VERIFIED, refetch checked 66 / matched 66, 17 requests |
| Original DB rebuilt from `bbc9b16` snapshot | logical `1e06fbb3…` (matches the MVP manifest) |

Repository size: tracked bytes 21,278,961 (`bbc9b16`) → 27,121,601 (+5.84 MB) before this handoff file.

## Unverified assumptions
- Publisher statements are taken as publisher declarations; their truth is not independently verified (by design).
- Latency figures are single-laptop, run-to-run variance up to ~3×.

## Known limitations
- 107 publisher-policy UNKNOWN revisions remain (undeclared roots / unresolved parents in community derivatives).
- Mobile REPLACE tables scroll horizontally; the verdict badge can be clipped inside the table at 390 px.
- Same-size-class metric was defined after the first comparison run (disclosed in the report).
- Owner validation of the 23 declarations is pending (B-009).

## Blockers
- None new. B-009 (owner validation) now also covers the 23 declarations and 8 rejections.

## Interface changes
- Additive only: `ReplacementCandidate.{status, failed_constraints, artifact_id, parameter_count, architecture, task}`;
  `PolicySummary.{organization_registry, accepted_foundation_sources, accepted_publisher_assertions}`; new
  `OrgRegistryInfo`; policy rule parameter `organization_registry`; new policy id `policy:acme-illustrative-strict@1`.

## Proposed updates for the coordinator
- TASKS: MV-026 → REVIEW; MV-017 → REVIEW (replacement UI additions); MV-021 → REVIEW (declarations need owner check).
- DECISIONS:
  - **D-035** Organization registries are registry-scoped and opt-in: `organization_registry` rule parameter; tagged
    attestations accepted only by the naming policy; registry data only inside rollback-only transactions; policies
    without their registry file are unselectable; illustrative registries disclosed everywhere.
  - **D-036** Replacement search evaluates every structurally fitting revision (no metadata pre-filter); ranking PASS →
    fewer failed categories → closest footprint → fewer open reasons → id; additive candidate fields.
- MEMORY:
  - M-038: `/resolve/<sha>/README.md` answers 307 → CDN, so each pinned file costs 2 bounded requests (publisher
    capture budget must be ≥ 2 × documents).
  - M-039: Relate stores refuse mixed corpora; overlaid evidence must carry the host store's `synthetic` flag.
  - M-040: Original DB rebuilds to `1e06fbb3…` from `git show bbc9b16:<old snapshot>`; expanded `22266d6e…`.
- STATE: canonical store figures above; real verdict table should add the five scenario replacements.

## Next recommended action
- Owner reviews declarations/rejections and D-035/D-036, then approves merge; redeploy only with approval.

## Instructions for the next agent
- Never write ACME/illustrative data into a committed store or snapshot; use `organization_overlay`.
- Resolve full 40-char SHAs from the snapshot, never from truncated displays (two test ids were caught this way).
