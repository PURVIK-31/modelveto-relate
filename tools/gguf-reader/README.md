# GGUF header reader

From this directory, install with `npm ci` and run the synthetic loopback suite with `npm test`. The live Qwen test runs from `backend` with `uv run pytest -q -m network tests/test_gguf_bridge.py`.

```powershell
node src/cli.mjs --url https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q2_k.gguf --max-bytes 16000000 --timeout-ms 20000
```

The CLI prints one [GGUF result](../../docs/API_CONTRACT.md#5-gguf-bridge-toolsgguf-reader-owner-codex-mv-006). The installed parser requests 2,000,000-byte ranges. The bridge checks each response's status, offset, extent, total length, encoding and streamed body length, and refuses ranges that would complete a download. The default budget is 16,000,000 body bytes and 32 HTTP attempts including redirects and retries. Counts reflect body bytes delivered to the reader, including a final over-limit chunk when applicable, and exclude HTTP headers and unread response bodies. Time limits cover response streaming and a 90-second inspection deadline. Only selected general fields and the first 128 base-model indexes are emitted.

The exact redirect allowlist covers the Hub, the documented HTTP CDN/LFS edges and known Xet HTTP bridge hostnames. The live Qwen fixture used `us.aws.cdn.hf.co`. The reader sends anonymous HTTP requests and uses no Xet protocol APIs. [Hub download host documentation](https://huggingface.co/docs/hub/en/models-downloading) · [Hugging Face staff CDN guidance](https://discuss.huggingface.co/t/how-to-get-a-list-of-all-huggingface-download-redirections-to-whitelist/30486/11)
