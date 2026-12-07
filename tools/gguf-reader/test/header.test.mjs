import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { guardedFetch, MAX_REQUESTS, validateSource } from "../src/guarded-fetch.mjs";
import { inspectHeader } from "../src/header.mjs";

// Synthetic GGUF v3 header and padding. No public model data or tensor weights.
function field(key, value) {
  const string = text => {
    const bytes = Buffer.from(text);
    const size = Buffer.alloc(8);
    size.writeBigUInt64LE(BigInt(bytes.length));
    return Buffer.concat([size, bytes]);
  };
  return Buffer.concat([string(key), Buffer.from([8, 0, 0, 0]), string(value)]);
}

const url = `https://huggingface.co/owner/repo/resolve/${"a".repeat(40)}/sample.gguf`;
const header = Buffer.alloc(24);
header.write("GGUF");
header.writeUInt32LE(3, 4);
header.writeBigUInt64LE(3n, 16);
const body = Buffer.alloc(2_000_000);
Buffer.concat([
  header,
  field("general.license", "é".repeat(2100)),
  field("general.base_model.0.repo_url", "https://huggingface.co/owner/parent"),
  field("tokenizer.secret", "omitted"),
]).copy(body);

async function check(t, handler, options) {
  const server = createServer(handler);
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  t.after(() => new Promise(resolve => {
    server.close(resolve);
    server.closeAllConnections();
  }));
  return inspectHeader(url, {
    transport: (target, init) => globalThis.fetch(
      `http://127.0.0.1:${server.address().port}/${target.hostname}`, init,
    ),
    ...options,
  });
}

function serveRange(res, bytes = body) {
  res.writeHead(206, { "content-range": "bytes 0-1999999/9000000" });
  res.end(bytes);
}

test("synthetic header through an approved redirect, with bounded selected fields", async t => {
  const hosts = new Set();
  const result = await check(t, (req, res) => {
    assert.equal(req.headers.range, "bytes=0-1999999");
    if (req.url === "/huggingface.co") {
      res.writeHead(302, { location: "https://us.aws.cdn.hf.co/key?signature=synthetic" }).end();
    } else {
      serveRange(res);
    }
  }, { hosts });
  assert.equal(result.status, "ok");
  assert.equal(result.bytes_transferred, 2_000_000);
  assert.equal(result.requests, 2);
  assert.deepEqual([...hosts], ["huggingface.co", "us.aws.cdn.hf.co"]);
  assert.deepEqual(result.keys_present, ["general.base_model.0.repo_url", "general.license"]);
  assert.equal(result.base_models[0].repo_url, "https://huggingface.co/owner/parent");
  assert.ok(Buffer.byteLength(result.general["general.license"]) <= 4096);
});

for (const [name, status, handler, options, requests] of [
  ["non-206", "range_not_supported", (_, res) => res.writeHead(200).end(body), {}, 1],
  ["missing artifact", "http_error", (_, res) => res.writeHead(404).end(), {}, 1],
  ["short Content-Range", "range_not_supported",
    (_, res) => res.writeHead(206, { "content-range": "bytes 0-10/9000000" }).end(), {}, 1],
  ["budget before request", "byte_cap_exceeded", () => assert.fail("unexpected request"), { maxBytes: 1 }, 0],
  ["refuse full artifact", "byte_cap_exceeded",
    (_, res) => res.writeHead(206, { "content-range": "bytes 0-9/10" }).end(), {}, 1],
  ["body exceeds cumulative cap", "byte_cap_exceeded",
    (_, res) => serveRange(res, Buffer.alloc(2_000_001)), { maxBytes: 2_000_000 }, 1],
  ["short body", "range_not_supported", (_, res) => serveRange(res, body.subarray(0, 100)), {}, 1],
  ["off-host redirect", "redirect_refused",
    (_, res) => res.writeHead(302, { location: "https://cdn-lfs.hf.co.example.org/file" }).end(), {}, 1],
  ["unpins redirect", "redirect_refused",
    (_, res) => res.writeHead(302, { location: "/owner/repo/resolve/main/sample.gguf" }).end(), {}, 1],
  ["contradictory revision header", "redirect_refused",
    (_, res) => res.writeHead(302, {
      location: "https://us.aws.cdn.hf.co/key?signature=synthetic", "x-repo-commit": "b".repeat(40),
    }).end(), {}, 1],
  ["malformed header", "parse_error", (_, res) => serveRange(res, Buffer.alloc(body.length)), {}, 1],
  ["timeout reading body", "timeout",
    (_, res) => res.writeHead(206, { "content-range": "bytes 0-1999999/9000000" }).write("GGUF"),
    { timeoutMs: 250 }, 1],
]) {
  test(name, async t => {
    const result = await check(t, handler, options);
    assert.equal(result.status, status, result.error);
    assert.equal(result.requests, requests);
  });
}

test("input validation refuses unsafe or unpinned URLs before using the transport", async () => {
  for (const input of [
    url.replace("https:", "http:"), url.replace("huggingface.co", "huggingface.co:444"),
    url.replace("https://", "https://user@"), url.replace("a".repeat(40), "main"),
    url.replace("sample", "%2e%2e/sample"), url + "?download=true", url.replace(".gguf", ".bin"),
  ]) {
    const result = await inspectHeader(input, { transport: () => assert.fail("unexpected transport call") });
    assert.equal(result.status, "redirect_refused");
    assert.equal(result.requests, 0);
  }
});

test("a redirect counts against the cumulative request budget", async () => {
  const source = validateSource(url);
  const stats = { bytes: 0, requests: MAX_REQUESTS - 1, hosts: new Set() };
  const guarded = guardedFetch(source, stats, {
    maxBytes: 2_000_000, timeoutMs: 1000,
    transport: async target => {
      assert.equal(target.hostname, "huggingface.co");
      return new Response(null, { status: 302, headers: { location: "https://us.aws.cdn.hf.co/synthetic" } });
    },
  });
  await assert.rejects(guarded(url, { headers: { range: "bytes=0-1999999" } }), {
    status: "byte_cap_exceeded",
  });
  assert.equal(stats.requests, MAX_REQUESTS);
  assert.equal(stats.bytes, 0);
});

test("retryable HTTP response consumes a request without consuming body bytes", async t => {
  let attempts = 0;
  const result = await check(t, (_, res) => {
    if (++attempts === 1) res.writeHead(503).end("synthetic retry");
    else serveRange(res);
  });
  assert.equal(result.status, "ok");
  assert.equal(result.requests, 2);
  assert.equal(result.bytes_transferred, 2_000_000);
});
