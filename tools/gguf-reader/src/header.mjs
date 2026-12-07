import { gguf } from "@huggingface/gguf";
import { guardedFetch, ReadError, validateSource } from "./guarded-fetch.mjs";

export const DEFAULT_MAX_BYTES = 16_000_000;
export const DEFAULT_TIMEOUT_MS = 20_000;
export const GENERAL_KEYS = [
  "general.architecture", "general.name", "general.basename", "general.finetune", "general.size_label",
  "general.license", "general.license.name", "general.license.link", "general.source.url",
  "general.source.repo_url", "general.base_model.count", "general.file_type",
  "general.quantization_version", "general.type",
];
const MAX_PARENT_INDEX = 127;
const BASE_KEY = /^general\.base_model\.(0|[1-9]\d{0,2})\.(name|organization|repo_url)$/;

function safeInteger(value) {
  if (!["number", "bigint"].includes(typeof value)) return null;
  const number = Number(value);
  return Number.isSafeInteger(number) && number >= 0 ? number : null;
}

function trimString(value) {
  const bytes = Buffer.from(value);
  if (bytes.length <= 4096) return value;
  // Decode only complete UTF-8 sequences and reserve room for the truncation indicator.
  let end = 4093;
  while ((bytes[end] & 0xc0) === 0x80) end--;
  return bytes.subarray(0, end).toString("utf8") + "…";
}

function generalValue(value) {
  if (typeof value === "string") return trimString(value);
  if (typeof value === "boolean") return value;
  return safeInteger(value);
}

function selectMetadata(metadata) {
  const general = {};
  const baseModels = new Map();
  const keysPresent = [];
  for (const key of GENERAL_KEYS) {
    if (Object.hasOwn(metadata, key)) {
      keysPresent.push(key);
      general[key] = generalValue(metadata[key]);
    }
  }
  for (const [key, value] of Object.entries(metadata)) {
    const match = BASE_KEY.exec(key);
    if (!match || Number(match[1]) > MAX_PARENT_INDEX) continue;
    const index = Number(match[1]);
    keysPresent.push(key);
    const parent = baseModels.get(index) ?? { index };
    parent[match[2]] = typeof value === "string" ? trimString(value) : null;
    baseModels.set(index, parent);
  }
  return {
    general,
    base_models: [...baseModels.values()].sort((a, b) => a.index - b.index),
    keys_present: keysPresent.sort(),
  };
}

export async function inspectHeader(url, {
  maxBytes = DEFAULT_MAX_BYTES, timeoutMs = DEFAULT_TIMEOUT_MS, transport, hosts = new Set(),
} = {}) {
  const start = performance.now();
  const stats = { bytes: 0, requests: 0, hosts };
  let outcome;
  try {
    if (!Number.isSafeInteger(maxBytes) || maxBytes < 1 || maxBytes > 48_000_000
      || !Number.isSafeInteger(timeoutMs) || timeoutMs < 1 || timeoutMs > 60_000) {
      throw new ReadError("parse_error", "Invalid byte or timeout limit");
    }
    const source = validateSource(url);
    const { metadata, tensorInfos, tensorInfoByteRange, parameterCount } = await gguf(source.href, {
      fetch: guardedFetch(source, stats, { maxBytes, timeoutMs, transport }),
      computeParametersCount: true,
    });
    const kvCount = safeInteger(metadata.kv_count);
    if (tensorInfoByteRange[1] > stats.bytes || kvCount === null || safeInteger(metadata.tensor_count) !== tensorInfos.length) {
      throw new ReadError("parse_error", "GGUF header metadata is inconsistent");
    }
    outcome = {
      status: "ok",
      kv_count: kvCount,
      tensor_count: tensorInfos.length,
      parameter_count: safeInteger(parameterCount),
      ...selectMetadata(metadata),
    };
  } catch (error) {
    outcome = {
      status: error instanceof ReadError ? error.status : "parse_error",
      error: error instanceof ReadError ? error.message : "Invalid or unsupported GGUF header",
    };
  }
  return {
    schema: "mv-gguf-header/1", url, ...outcome, bytes_transferred: stats.bytes,
    requests: stats.requests, elapsed_ms: Math.round(performance.now() - start),
    parser: "@huggingface/gguf", parser_version: "0.4.6",
  };
}
