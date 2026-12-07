import { setTimeout as delay } from "node:timers/promises";

export const HUB = "huggingface.co";
const STORAGE_HOSTS = new Set([
  "us.aws.cdn.hf.co", "us.gcp.cdn.hf.co",
  "cas-bridge.xethub.hf.co", "cas-bridge.xethub-eu.hf.co",
  "cdn-lfs-us-1.hf.co", "cdn-lfs-eu-1.hf.co", "cdn-lfs.hf.co", "cdn-lfs.huggingface.co",
]);
const REDIRECTS = new Set([301, 302, 303, 307, 308]);
const SOURCE = /^https:\/\/huggingface\.co\/([\w.-]+\/)?([\w.-]+)\/resolve\/([0-9a-f]{40})\/([^?#]+)\.gguf$/iu;
export const MAX_REQUESTS = 32;
const MAX_REDIRECTS = 4;

export class ReadError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function safeHttps(url) {
  return url.protocol === "https:" && !url.port && !url.username && !url.password && !url.hash;
}

export function validateSource(input) {
  const match = SOURCE.exec(input);
  if (!match || /[\s\\]/u.test(input) || input.length > 4096) {
    throw new ReadError("redirect_refused", "Expected a pinned Hugging Face GGUF resolve URL");
  }
  const url = new URL(input);
  const parts = [match[1]?.slice(0, -1), match[2], ...match[4].split("/")].filter(part => part !== undefined);
  for (const part of parts) {
    let decoded;
    try {
      decoded = decodeURIComponent(part);
    } catch {
      throw new ReadError("redirect_refused", "Invalid path encoding");
    }
    if (!decoded || decoded === "." || decoded === ".." || /[/%\\?#\p{Cc}]/u.test(decoded)) {
      throw new ReadError("redirect_refused", "Unsafe source path");
    }
  }
  if (!safeHttps(url) || url.hostname !== HUB || url.pathname !== input.slice(input.indexOf("/", 8))) {
    throw new ReadError("redirect_refused", "Non-canonical source URL");
  }
  return url;
}

function redirectTarget(location, from, source) {
  let target;
  try {
    if (!location) throw new Error();
    target = new URL(location, from);
  } catch {
    throw new ReadError("redirect_refused", "Invalid redirect URL");
  }
  // The Hub may append query parameters. On the Hub itself, retain the exact pinned path.
  if (!safeHttps(target) || !(STORAGE_HOSTS.has(target.hostname)
    || (target.hostname === HUB && target.pathname === source.pathname))) {
    throw new ReadError("redirect_refused", "Redirect outside the approved Hub and storage URLs");
  }
  return target;
}

function rangeLength(response, start, end, stats, maxBytes) {
  const headers = response.headers;
  const value = /^bytes (\d+)-(\d+)\/(\d+)$/i.exec(headers.get("content-range") ?? "");
  const [first, last, total] = value ? value.slice(1).map(Number) : [];
  const length = last - first + 1;
  const contentLength = headers.get("content-length");
  const encoding = headers.get("content-encoding");
  if (![first, last, total].every(Number.isSafeInteger) || first !== start || first > last
    || total <= last || last !== Math.min(end, total - 1)
    || (stats.total !== undefined && stats.total !== total)
    || (contentLength !== null && (!/^\d+$/.test(contentLength) || Number(contentLength) !== length))
    || (encoding !== null && encoding.toLowerCase() !== "identity")
    || !response.body) {
    throw new ReadError("range_not_supported", "Invalid or inconsistent byte range response");
  }
  if (length > maxBytes - stats.bytes || last === total - 1) {
    throw new ReadError("byte_cap_exceeded", "Range would exceed the byte budget or reach the end of the artifact");
  }
  stats.total = total;
  return length;
}

export function guardedFetch(source, stats, { maxBytes, timeoutMs, transport = fetch }) {
  const deadline = AbortSignal.timeout(90_000);
  const pinnedSha = SOURCE.exec(source.href)[3].toLowerCase();
  return async (input, init) => {
    const range = new Headers(init.headers).get("range");
    const bounds = /^bytes=(\d+)-(\d+)$/.exec(range ?? "");
    const [start, end] = bounds ? bounds.slice(1).map(Number) : [];
    if (input !== source.href || ![start, end].every(Number.isSafeInteger)
      || start !== stats.bytes || start > end) {
      throw new ReadError("range_not_supported", "Parser requested an unexpected byte range");
    }
    if (end - start + 1 > maxBytes - stats.bytes) {
      throw new ReadError("byte_cap_exceeded", "Range exceeds the remaining byte budget");
    }

    let target = source;
    let hop = 0;
    let retries = 0;
    while (true) {
      if (stats.requests >= MAX_REQUESTS) {
        throw new ReadError("byte_cap_exceeded", "HTTP request budget exhausted");
      }
      const signal = AbortSignal.any([deadline, AbortSignal.timeout(timeoutMs)]);
      let response;
      let reader;
      try {
        signal.throwIfAborted();
        stats.requests++;
        response = await transport(target, {
          redirect: "manual", signal, headers: { range, "accept-encoding": "identity" },
        });
        stats.hosts.add(target.hostname);
        const revision = response.headers.get("x-repo-commit");
        if (revision !== null && revision !== pinnedSha) {
          throw new ReadError("redirect_refused", "Response reported a different source revision");
        }
        if (REDIRECTS.has(response.status)) {
          if (hop++ >= MAX_REDIRECTS) throw new ReadError("redirect_refused", "Too many redirects");
          target = redirectTarget(response.headers.get("location"), target, source);
          continue;
        }
        const retryAfter = response.headers.get("retry-after");
        const retryMs = retryAfter
          ? (/^\d+$/.test(retryAfter) ? Number(retryAfter) * 1000 : Date.parse(retryAfter) - Date.now())
          : 250 * 2 ** retries;
        if ((response.status === 429 || response.status >= 500) && retries < 2
          && Number.isFinite(retryMs) && retryMs <= 5000) {
          retries++;
          await response.body?.cancel();
          await delay(Math.max(250, retryMs), undefined, { signal });
          continue;
        }
        if (response.status !== 206) {
          const status = response.status >= 400 && response.status !== 416 ? "http_error" : "range_not_supported";
          throw new ReadError(status, `Expected HTTP 206, received ${response.status}`);
        }
        const length = rangeLength(response, start, end, stats, maxBytes);
        const buffer = new Uint8Array(length);
        reader = response.body.getReader();
        let offset = 0;
        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          stats.bytes += value.byteLength;
          if (stats.bytes > maxBytes) throw new ReadError("byte_cap_exceeded", "Stream exceeded byte budget");
          if (value.byteLength > length - offset) {
            throw new ReadError("range_not_supported", "Body longer than Content-Range");
          }
          buffer.set(value, offset);
          offset += value.byteLength;
        }
        if (offset !== length) throw new ReadError("range_not_supported", "Body shorter than Content-Range");
        return new Response(buffer, { status: 206, headers: { "content-range": response.headers.get("content-range") } });
      } catch (error) {
        if (signal.aborted) throw new ReadError("timeout", "HTTP request or inspection timed out");
        if (error instanceof ReadError) throw error;
        throw new ReadError("http_error", reader ? "HTTP response stream interrupted" : "HTTP request failed");
      } finally {
        if (reader) await reader.cancel().catch(() => {});
        else await response?.body?.cancel().catch(() => {});
      }
    }
  };
}
