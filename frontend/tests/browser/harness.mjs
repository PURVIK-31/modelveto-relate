// Shared helpers for the browser scripts: free ports, managed child processes that are always
// cleaned up (process trees on Windows), HTTP readiness and a Chromium launcher.
import { spawn, spawnSync } from "node:child_process";
import { createServer } from "node:net";
import { chromium } from "playwright";

const managed = new Set();

/** A port from `envName` if set, otherwise a free one picked by the OS. */
export async function resolvePort(envName) {
  const fromEnv = process.env[envName];
  if (fromEnv) {
    const port = Number(fromEnv);
    if (!Number.isInteger(port) || port <= 0 || port > 65535) {
      throw new Error(`${envName}=${fromEnv} is not a valid port`);
    }
    return port;
  }
  return await new Promise((resolve, reject) => {
    const srv = createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

/** Spawn a child we own; it (and its tree) is killed by `stopAll()` or on exit. */
export function startManaged(command, args, options = {}) {
  const isWin = process.platform === "win32";
  const proc = spawn(command, args, {
    stdio: ["ignore", "pipe", "pipe"],
    shell: isWin,
    detached: !isWin, // own process group on POSIX so the whole tree can be signalled
    ...options,
  });
  proc.output = "";
  proc.stdout?.on("data", (c) => (proc.output += c.toString()));
  proc.stderr?.on("data", (c) => (proc.output += c.toString()));
  managed.add(proc);
  return proc;
}

function killTree(proc) {
  if (!proc?.pid || proc.exitCode !== null) return;
  if (process.platform === "win32") {
    // Synchronous, so the tree is gone before this process exits.
    spawnSync("taskkill", ["/pid", String(proc.pid), "/T", "/F"], { stdio: "ignore" });
  } else {
    try {
      process.kill(-proc.pid, "SIGTERM");
    } catch {
      proc.kill("SIGTERM");
    }
  }
}

export function stopAll() {
  for (const proc of managed) killTree(proc);
  managed.clear();
}

process.on("exit", stopAll);
for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => {
    stopAll();
    process.exit(130);
  });
}

export async function waitForHttp(url, proc, timeoutMs = 30000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    if (proc && proc.exitCode !== null) {
      throw new Error(`Process for ${url} exited early (code ${proc.exitCode}):\n${proc.output}`);
    }
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch {
      // not up yet
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`Timed out waiting for ${url}\n${proc?.output ?? ""}`);
}

export async function launchBrowser() {
  for (const channel of ["msedge", "chrome"]) {
    try {
      return await chromium.launch({ channel, headless: true });
    } catch {
      // try the next installed Chromium channel
    }
  }
  return await chromium.launch({ headless: true });
}

/**
 * Vite CLI arguments for an isolated test server on 127.0.0.1. `--bypass-lock` is needed because
 * Vite 8 refuses a second server for the same project even on a different port, which would make
 * the tests depend on no developer server running. Ports are unique per run, so nothing collides.
 */
export function viteArgs(mode, port) {
  const base = mode === "preview" ? ["vite", "preview"] : ["vite"];
  return [...base, "--host", "127.0.0.1", "--port", String(port), "--strictPort", "--bypass-lock"];
}

export const NPX = process.platform === "win32" ? "npx.cmd" : "npx";
