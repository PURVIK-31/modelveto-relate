# tests/integration — cross-component tests (owner: Codex, reviewed by Claude)

End-to-end flows on temporary stores: ingest fixtures → graph → audit → simulate → export → verify; certificate
tamper suite (CERTIFICATE_SPEC §6); GGUF bridge safety against a local HTTP server. Run from `backend/` once added:
`uv run pytest -q ../tests/integration`.
