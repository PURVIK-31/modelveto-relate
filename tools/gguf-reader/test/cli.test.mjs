import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { copyFile, mkdtemp, rmdir, unlink } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";
import { promisify } from "node:util";

test("CLI preserves the requested URL when the parser package is absent", async t => {
  const root = await mkdtemp(join(tmpdir(), "modelveto-gguf-cli-"));
  const copied = join(root, "cli.mjs");
  const files = ["cli.mjs", "header.mjs", "guarded-fetch.mjs"];
  await Promise.all(files.map(file => copyFile(new URL(`../src/${file}`, import.meta.url), join(root, file))));
  t.after(async () => {
    await Promise.all(files.map(file => unlink(join(root, file))));
    await rmdir(root);
  });
  const url = `https://huggingface.co/synthetic/example/resolve/${"a".repeat(40)}/tiny.gguf`;
  const { stdout } = await promisify(execFile)(process.execPath, [copied, "--url", url], { timeout: 5000 });
  const result = JSON.parse(stdout);
  assert.equal(result.url, url);
  assert.equal(result.status, "http_error");
  assert.equal(result.requests, 0);
  assert.match(result.error, /dependencies are unavailable/);
});
