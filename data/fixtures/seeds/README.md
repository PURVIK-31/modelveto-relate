# Feasibility seeds

`feasibility.yaml` defines handpicked model IDs, ten capped high-download discovery queries and the initial GGUF inspection list. The [feasibility report](../../../FEASIBILITY_FINDINGS.md) records the resolved sample and replay commands. Initial selection is deliberately biased towards declared derivatives, permissive metadata labels and multi-parent claims.

From `backend`, run `uv run python -m app.ingestion.feasibility`. The command writes normalized results and evidence records under the ignored `data/cache/` directory. Install the [GGUF reader](../../../tools/gguf-reader/README.md) first. Use `--replay` with a checked-in snapshot for exact revision IDs and `--repo` to limit that replay. Use an empty `--cache` directory for a fresh network run or `--offline` to use existing cached evidence only.
