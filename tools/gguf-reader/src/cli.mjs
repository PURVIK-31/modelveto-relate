import { parseArgs } from "node:util";

let url = "";
let result;
try {
  const { values } = parseArgs({
    options: {
      url: { type: "string" },
      "max-bytes": { type: "string" },
      "timeout-ms": { type: "string" },
    },
  });
  url = values.url ?? "";
  const { DEFAULT_MAX_BYTES, DEFAULT_TIMEOUT_MS, inspectHeader } = await import("./header.mjs");
  result = await inspectHeader(url, {
    maxBytes: Number(values["max-bytes"] ?? DEFAULT_MAX_BYTES),
    timeoutMs: Number(values["timeout-ms"] ?? DEFAULT_TIMEOUT_MS),
  });
} catch (error) {
  const unavailable = error.code === "ERR_MODULE_NOT_FOUND";
  result = {
    schema: "mv-gguf-header/1", url, status: unavailable ? "http_error" : "parse_error",
    error: unavailable ? "GGUF reader dependencies are unavailable. Run npm ci in tools/gguf-reader."
      : "Invalid GGUF reader invocation",
    bytes_transferred: 0, requests: 0, elapsed_ms: 0,
    parser: "@huggingface/gguf", parser_version: "0.4.6",
  };
}
process.stdout.write(JSON.stringify(result) + "\n");
