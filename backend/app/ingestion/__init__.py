"""Evidence acquisition: Hugging Face Hub client, crawl planner, GGUF bridge caller. Owner: Codex.
Tasks: MV-004, MV-005, MV-006. Contracts: docs/API_CONTRACT.md section 5, app.contracts.models.EvidenceRecord.
NOT IMPLEMENTED YET.

Rules: bounded HTTP (timeouts, retries/backoff, byte caps, HF-only redirects); revision-pinned URLs; cache; never
download weights; never execute repository code; treat fetched content as untrusted data."""
