# Handoff — Claude Code — MVP real-world workflow (B-004, MV-013, MV-024, MV-014/019, canonical store)

- **Agent:** Claude Code (integration coordinator / backend owner)
- **Task ID(s):** B-004 (MV-033), MV-013 hardening, MV-024, MV-014/MV-019 concurrency + security, MV-026/MV-034
  canonical store, integration of Codex `f00b015` and Antigravity `f8b0212`
- **Branch / worktree:** `agent/claude-backend` (code) · `main` (merges, records)
- **Starting commit:** main `baebd66` · **Ending:** main `0f7d5d6` + this records commit
- **Date/time (IST):** 2026-12-06 17:00

## Objective
Owner message "Feasibility approval and MVP completion": resolve B-004 with publisher-declared evidence under a
separate policy; complete the real replacement; harden certificates (claim payloads, modes, refetch); generate the
canonical real store; scanner + MCP firewall workflow; API/MCP concurrency and public-deployment rules; integration.

## Actual changes
- Contracts (engine 0.3.0, mv-policy/0.3, mv-api/0.3): FoundationClaim `assertion` + `binding`; source kind
  `publisher_documentation`; `VerificationStatus.MALFORMED`; `VerificationResult.modes/refetch`; scanner types;
  `payload_too_large`; Health `working_copy/public_mode`.
- `app/evidence/foundation.py` (binding rule), `publisher.py` (reviewed capture), `fetch.py` (bounded HF + versioned
  arXiv fetcher); foundation claims now derived by `reconcile.derive`; engine §4.3 acceptance; policy loader validation;
  `data/policies/publisher-documented-origin.yaml`; `data/evidence/publisher-origin/` (declarations + 6 records).
- Verifier: full-payload claim comparison, id recomputation, strict typed containers, identifier checks, aggregate
  byte cap, `--refetch` (`app/certificates/refetch.py`); replay uses derived foundation claims.
- Corpus: `--export-snapshot`, `--evidence-snapshot`, `--pack`; canonical snapshot + `data/modelveto.rl` +
  `data/modelveto.manifest.json`; real certificates `data/certificates/real/`.
- `app/scanner/` + CLI `scan`/`audit-repo`; MCP `audit_repository`, `export_certificate`; `app/mcp/demo.py`.
- GraphWorker private working copies (+ stale sweep); API body cap, public mode, manifest preload confinement.
- Demo manifest adds `allowed_architectures: [llama]` (tightening; Doey itself is llama).
- Integration edits outside my modules (minimal, test-only): Codex `tests/realdata/test_independent_integrity.py`
  strict-xfail → asserts the structured `MALFORMED` status (the bug it tracked is fixed).

## Commands executed (key, actual)
```
uv run python -m app.evidence.publisher --declarations ../data/evidence/publisher-origin/declarations.yaml --out …   # network: 10 requests
uv run python -m app.evidence.corpus --store … --snapshot …=… (×4) --pack ../data/evidence/public-demo-v1.json \
   --records ../data/evidence/publisher-origin/records-2026-12-06.json --export-snapshot ../data/evidence/canonical/…
uv run python -m app.evidence.corpus --store ../data/modelveto.rl --force --evidence-snapshot ../data/evidence/canonical/…
uv run python -m app.cli simulate app:demo-local-assistant --slot chat --candidate hf:bartowski/SmolLM2-135M-Instruct-GGUF@09816acd… \
   --policy publisher-documented-origin --store <copy> --export ../data/certificates/real/simulate-doey-to-smollm2-135m-publisher-origin
uv run python -m app.cli verify <bundle> --refetch ; uv run python -m app.cli replay <bundle> --store <new.rl>
uv run python -m app.mcp.demo [--policy policy:strict-permissive@1]
```

## Test results
| Command | Result (actual) |
|---|---|
| main `uv run pytest -q` | 242 passed, 1 skipped (symlink, Windows), 2 deselected; ruff clean |
| `node --test` (gguf-reader) | 17 passed |
| frontend lint / test / build / test:browser / test:e2e | clean / 7 passed / OK / PASS / PASS |
| real certs verify --refetch / replay | VERIFIED (60/60, 122/122 matched) / REPRODUCED (5 and 8 checks) |
| `python -m app.mcp.demo` | publisher policy: BLOCK → PASS, VERIFIED; strict: BLOCK → UNKNOWN, VERIFIED |
Failures met and fixed: identifier check too strict for unpinned Hub API URLs (parsed exactly now); pydantic lax
coercion (strict containers); engine 0.2 bundles verified (bumped to 0.3.0); CRLF from `write_text` (M-026); CLI
rollback needed a writable store (scratch copy); Codex strict-xfail and frontend pending list after merges.

## Unverified assumptions / limitations
- Publisher assertion classes are reviewed readings (Claude), corroborated by Codex's independent capture (same hashes,
  M-027) but pending owner validation (B-009). The sources do not state checkpoint initialization.
- Slot facts come from Hub API fields; SmolLM2-360M-Instruct-GGUF has no Hub task, so it is UNKNOWN in the slot (not
  relaxed).
- E2E browser suite runs on the synthetic store (B-010). Unsigned bundles: CERTIFICATE_SPEC §1.1.

## Interface changes
mv-api/0.3 / mv-policy/0.3 / engine 0.3.0 as above (FoundationClaim ids now include assertion and binding).

## Instructions for the other agents
- **Codex:** `git merge main`. Review `app/scanner/` (MV-024) and add adversarial scanner cases; review
  `app/evidence/foundation.py` binding rule and the publisher declarations against your dossier; extend MV-013
  adversarial tests to the new statuses (MALFORMED, identifier and payload checks) and `verify --refetch`; MV-020 with
  both policies; MV-026 expansion via `corpus --pack`/`--snapshot` (coordinate before changing the canonical store).
- **Antigravity:** `git merge main`. Adopt KNOWN_PENDING fields (B-006) — the contract test fails until KNOWN_PENDING
  is updated with them; show policy choice (strict vs publisher-documented-origin), FoundationClaim assertion/binding
  and the "publisher-declared, not independently verified" wording, verification `modes`; run E2E on the canonical
  store (B-010: `MODELVETO_MANIFESTS=data/manifests/demo-local-assistant.yaml`).
- **Owner:** B-009 manual validation (findings, SmolLM2 declarations); MV-023 submission decisions.
