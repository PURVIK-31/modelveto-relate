// Live end-to-end check: real FastAPI on the canonical store (public mode, working copy) + Vite + Chromium.
// Ports: MODELVETO_E2E_API_PORT / MODELVETO_E2E_WEB_PORT, or free ports chosen at run time.
import assert from "node:assert/strict";
import { existsSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import {
  NPX,
  launchBrowser,
  resolvePort,
  startManaged,
  stopAll,
  viteArgs,
  waitForHttp,
} from "./harness.mjs";

const ROOT = resolve(process.cwd(), "..");
const BACKEND_DIR = resolve(ROOT, "backend");

function resolvePython() {
  if (process.env.MODELVETO_PYTHON) return process.env.MODELVETO_PYTHON;
  const win = resolve(BACKEND_DIR, ".venv/Scripts/python.exe");
  if (process.platform === "win32" && existsSync(win)) return win;
  const posix = resolve(BACKEND_DIR, ".venv/bin/python");
  if (existsSync(posix)) return posix;
  return process.platform === "win32" ? "python" : "python3";
}

const PYTHON = resolvePython();
const STORE_PATH = process.env.MODELVETO_STORE ?? resolve(ROOT, "data/modelveto.rl");
const CERT_DIR = resolve(ROOT, ".tmp/e2e-real-certs");
const SCREENSHOT_DIR = resolve(process.cwd(), "test-results/screenshots");

if (!existsSync(STORE_PATH)) {
  throw new Error(
    `Canonical store not found at ${STORE_PATH}. Set MODELVETO_STORE or generate data/modelveto.rl.`,
  );
}
mkdirSync(SCREENSHOT_DIR, { recursive: true });

const API_PORT = await resolvePort("MODELVETO_E2E_API_PORT");
const WEB_PORT = await resolvePort("MODELVETO_E2E_WEB_PORT");
const API = `http://127.0.0.1:${API_PORT}/api`;
const WEB = `http://127.0.0.1:${WEB_PORT}/`;

// Verdict colours from the DESIGN.md tokens, as the browser computes them.
const COLOR = {
  BLOCK: "rgb(180, 35, 24)",
  UNKNOWN: "rgb(161, 92, 7)",
  PASS: "rgb(6, 118, 71)",
};

const backendProc = startManaged(
  PYTHON,
  ["-m", "uvicorn", "app.api.main:app", "--host", "127.0.0.1", "--port", String(API_PORT)],
  {
    cwd: BACKEND_DIR,
    shell: false,
    env: {
      ...process.env,
      DO_NOT_TRACK: "1",
      MODELVETO_STORE: STORE_PATH,
      MODELVETO_CERT_DIR: CERT_DIR,
      MODELVETO_WORKING_COPY: "1",
      MODELVETO_MANIFESTS: "data/manifests/demo-local-assistant.yaml",
      MODELVETO_PUBLIC: "1",
      // Public mode keeps every other limit; only the per-client request rate is raised, because one
      // scripted user runs about 15 audits a minute (~6 requests each). 429 handling is unit-tested.
      MODELVETO_RATE_PER_MIN: "1200",
      MODELVETO_RATE_BURST: "200",
      MODELVETO_CORS_ORIGINS: `http://127.0.0.1:${WEB_PORT}`,
    },
  },
);

const viteProc = startManaged(NPX, viteArgs("dev", WEB_PORT), {
  cwd: process.cwd(),
  env: { ...process.env, VITE_API_BASE_URL: API },
});

let browser;
try {
  await waitForHttp(`${API}/health`, backendProc);
  await waitForHttp(WEB, viteProc);

  browser = await launchBrowser();
  const context = await browser.newContext({ viewport: { width: 1440, height: 960 } });
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  const shot = (name, fullPage = false) =>
    page.screenshot({ path: resolve(SCREENSHOT_DIR, name), fullPage });
  const stage = (name) => page.getByRole("button", { name, exact: true }).click();
  const verdictSection = page.locator('section[aria-label="Policy verdict"]');
  const verdictMark = verdictSection.locator('[role="status"]').first();
  async function expectVerdict(verdict) {
    await verdictSection
      .getByRole("status", { name: new RegExp(`^${verdict}:`) })
      .first()
      .waitFor({ timeout: 15000 });
    const color = await verdictMark.evaluate((el) => getComputedStyle(el).color);
    assert.equal(color, COLOR[verdict], `verdict colour for ${verdict}`);
    // Wait until evidence hydration has finished (works when the form is folded on phones too).
    await page.locator('main[aria-busy="false"]').waitFor({ timeout: 20000 });
  }

  await page.goto(`${WEB}app`, { waitUntil: "networkidle" });

  // 1. Live health readout (real canonical store, public mode, working copy)
  await page.getByTestId("backend-health-badge").waitFor({ timeout: 15000 });
  const healthText = await page.getByTestId("backend-health-badge").innerText();
  assert.match(healthText, /Relate 1\.5\.0/);
  assert.match(healthText, /corpus:\s*real/);
  assert.match(healthText, /public/);
  assert.match(healthText, /working-copy/);

  // 2. Real OneLLM BLOCK (app:demo-local-assistant, strict-permissive@1), backed by both ancestry routes
  await page.getByLabel("Policy profile").selectOption("policy:strict-permissive@1");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("BLOCK");
  const verdictText = await verdictSection.innerText();
  assert.match(verdictText, /Synthetic project wiring · real model evidence/);
  assert.match(verdictText, /meta-llama\/Llama-3\.2-1B-Instruct/);
  assert.match(verdictText, /llama3\.2/);
  assert.match(verdictText, /2 declared ancestry route/);
  await page.locator('ol[aria-label="Traced path"] li').last().waitFor();
  await page.waitForTimeout(700); // let the path entrance settle before the capture
  await shot("desktop-1-audit.png");

  const explainAction = verdictSection.getByRole("button", { name: "Explain the lineage" });
  const explainBox = await explainAction.boundingBox();
  assert.ok(explainBox && explainBox.y + explainBox.height <= 960, "audit next action should be visible on desktop");
  await explainAction.click();
  const nodes = page.getByRole("group", { name: "Graph nodes (keyboard accessible)" });
  // Route A: the GGUF names the Meta base directly. Route B: through the intermediate fine-tune.
  await nodes.getByRole("button", { name: "OneLLM-Doey-V1-Llama-3.2-1B-it", exact: true }).waitFor();
  await nodes.getByRole("button", { name: "Llama-3.2-1B-Instruct", exact: true }).waitFor();
  await page.getByTestId("lineage-cytoscape-canvas").waitFor();
  await page.getByRole("region", { name: /Card vs GGUF evidence comparison/i }).waitFor();
  await page.waitForTimeout(500);
  await shot("desktop-2-explain.png");

  // 3. SmolLM2-135M under strict-permissive@1 -> UNKNOWN
  await stage("Audit");
  await page.getByRole("button", { name: "Model Revision" }).click();
  await page.getByLabel("Hugging Face Repo ID").fill("bartowski/SmolLM2-135M-Instruct-GGUF");
  await page.getByLabel("Commit SHA").fill("09816acd5d99df7be770d85ea30822623dab342c");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("UNKNOWN");

  // 4. The same revision under publisher-documented-origin@1 -> PASS
  await page.getByLabel("Policy profile").selectOption("policy:publisher-documented-origin@1");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("PASS");

  // 4b. Other real repositories from the store, via the example presets
  await page.getByRole("button", { name: "Llama 3.1 8B", exact: true }).click();
  await expectVerdict("BLOCK");
  assert.match(await verdictSection.innerText(), /Meta-Llama-3\.1-8B-Instruct-GGUF/);
  await page.getByRole("button", { name: "TinyLlama 1.1B", exact: true }).click();
  await expectVerdict("UNKNOWN");
  assert.match(await verdictSection.innerText(), /TinyLlama-1\.1B-Chat-v1\.0-GGUF/);

  // 5. Project under publisher-documented-origin@1 -> BLOCK, then native-transaction simulations
  await page.getByRole("button", { name: "Project Manifest" }).click();
  await page.getByLabel("Application ID").fill("app:demo-local-assistant");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("BLOCK");
  await stage("Replace");

  // 5a. The figure must replay the backend's answer: simulate rank 2 and compare with its own row.
  const row2Verdict = (
    await page.locator("tr", { has: page.getByTestId("simulate-btn-2") }).getByRole("status").innerText()
  ).trim();
  await page.getByTestId("simulate-btn-2").click();
  await page
    .getByTestId("simulation-after-verdict")
    .filter({ hasText: row2Verdict })
    .waitFor({ timeout: 15000 });
  const after2 = await page.getByTestId("simulation-after-verdict").innerText();
  if (row2Verdict !== "PASS") assert.ok(!after2.includes("PASS"), `rank 2 is ${row2Verdict}; figure shows ${after2}`);

  // 5a'. The original MVP demonstration: OneLLM -> SmolLM2-135M-Instruct-GGUF, BLOCK -> PASS, still reachable from
  // its own row (the backend now ranks SmolLM2-1.7B first; the 135M is a lower-ranked PASS).
  const row135 = page.locator("tr", { hasText: "bartowski/SmolLM2-135M-Instruct-GGUF@09816acd" });
  assert.equal(await row135.count(), 1, "the original SmolLM2-135M replacement is listed");
  assert.match(await row135.getByRole("status").innerText(), /PASS/);
  assert.equal(
    await row135.locator("xpath=ancestor::section[1]").getAttribute("aria-label"),
    "Approved under this policy",
  );
  await row135.getByRole("button", { name: "Simulate" }).click();
  // Wait for THIS simulation (the previous one may already show PASS), then read its verdicts.
  await page
    .getByTestId("simulation-rollback-card")
    .filter({ hasText: "→ SmolLM2-135M-Instruct-GGUF" })
    .waitFor({ timeout: 15000 });
  assert.match(await page.getByTestId("simulation-after-verdict").innerText(), /PASS/);
  assert.match(await page.getByTestId("simulation-before-verdict").innerText(), /BLOCK/);
  assert.match(await page.getByTestId("simulation-rollback-card").innerText(), /Graph restored after rollback/i);

  // 5b. Rank 1 (the top-ranked PASS candidate, chosen by the backend) flips BLOCK -> PASS, with verified rollback.
  await page.getByTestId("simulate-btn-1").click();
  await page.getByTestId("simulation-after-verdict").filter({ hasText: "PASS" }).waitFor({ timeout: 15000 });
  assert.match(await page.getByTestId("simulation-before-verdict").innerText(), /BLOCK/);
  const simText = await page.getByTestId("simulation-rollback-card").innerText();
  assert.match(simText, /Graph restored after rollback/i);
  assert.match(simText, /Nothing persisted/i);
  assert.match(simText, /Store hash before and after match/i);
  await page.waitForTimeout(600);
  await shot("desktop-3-replace.png");

  // 6. Certificate export and offline verification
  await stage("Verify");
  await page.getByTestId("export-cert-btn").click();
  await page.getByTestId("export-cert-result").waitFor({ timeout: 15000 });
  await page.getByTestId("verify-cert-btn").click();
  await page.getByTestId("verification-result-card").waitFor({ timeout: 15000 });
  const verifyText = await page.getByTestId("verification-result-card").innerText();
  assert.match(verifyText, /claimed:\s*PASS/i);
  assert.match(verifyText, /recomputed:\s*PASS/i);
  await page.getByRole("status", { name: /Certificate verification status: VERIFIED/ }).waitFor();
  await page.waitForTimeout(600);
  await shot("desktop-4-verify.png");

  // 7. The original graph is unchanged: re-audit under strict-permissive@1 -> still BLOCK
  await page.getByLabel("Policy profile").selectOption("policy:strict-permissive@1");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("BLOCK");

  // 8. 404 error envelope is shown, never a verdict
  await page.getByRole("button", { name: "Model Revision" }).click();
  await page.getByLabel("Hugging Face Repo ID").fill("nonexistent/model");
  await page.getByLabel("Commit SHA").fill("");
  await page.getByTestId("run-audit-btn").click();
  await page.getByTestId("api-error-banner").waitFor({ timeout: 15000 });
  const notFound = await page.getByTestId("api-error-banner").innerText();
  assert.match(notFound, /not_found/i);
  assert.match(notFound, /pinned in its store/i);
  assert.equal(await verdictSection.count(), 0, "no stale verdict next to the error");

  // 9. Offline real evidence: an actual Relate WASM query in the browser
  await page.getByRole("button", { name: "Real evidence", exact: true }).click();
  await page.getByTestId("real-evidence-not-evaluated").waitFor();
  await page.getByTestId("wasm-run-query-btn").click();
  await page
    .locator('[data-testid="wasm-status-badge"]', { hasText: "status: ready" })
    .waitFor({ timeout: 20000 });
  assert.match(
    await page.getByTestId("wasm-ancestry-results").innerText(),
    /meta-llama\/Llama-3\.2-1B-Instruct/,
  );
  await shot("desktop-5-real-evidence.png", true);

  // 10. Mobile (390x844): the verdict lands in the first viewport; all four stages render
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Live API", exact: true }).click();
  // On phones the target form folds to a one-line summary once a verdict exists.
  const edit = page.getByRole("button", { name: "Edit", exact: true });
  if (await edit.isVisible()) await edit.click();
  await page.getByRole("button", { name: "Project Manifest" }).click();
  await page.getByLabel("Application ID").fill("app:demo-local-assistant");
  await page.getByLabel("Policy profile").selectOption("policy:publisher-documented-origin@1");
  await page.getByTestId("run-audit-btn").click();
  await expectVerdict("BLOCK");
  await page.evaluate(() => window.scrollTo(0, 0));
  const box = await verdictMark.boundingBox();
  assert.ok(box && box.y + box.height <= 844, `mobile verdict below the first viewport (y=${box?.y})`);
  const mobileSubject = await verdictSection.getByRole("heading", { level: 1 }).boundingBox();
  assert.ok(mobileSubject && box.y < mobileSubject.y, "the mobile decision should precede the model name");
  const mobileNext = await verdictSection.getByRole("button", { name: "Explain the lineage" }).boundingBox();
  assert.ok(mobileNext && mobileNext.y + mobileNext.height <= 844, "audit next action should be visible on mobile");
  const noSideScroll = () =>
    page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth);
  await page.waitForTimeout(650); // capture the complete traced path
  await shot("mobile-1-audit.png");
  await stage("Explain");
  await page.waitForTimeout(500);
  await shot("mobile-2-explain.png");
  await stage("Replace");
  await page.getByTestId("simulate-btn-1").click();
  await page.getByTestId("simulation-after-verdict").filter({ hasText: "PASS" }).waitFor({ timeout: 15000 });
  await page.waitForTimeout(600);
  assert.ok(await noSideScroll(), "mobile Replace stage must not scroll sideways");
  // Every candidate's verdict badge must be fully visible at 390 px: not clipped by the table's scroll box,
  // the panel, or the viewport (it was clipped before the stacked mobile rows).
  const clipped = await page.evaluate(() => {
    const out = [];
    const rows = document.querySelectorAll('section[aria-label="Replacement candidates"] tbody tr');
    for (const tr of rows) {
      const badge = tr.querySelector('[role="status"]');
      if (!badge) {
        out.push(`row without verdict badge: ${tr.textContent?.slice(0, 60)}`);
        continue;
      }
      const b = badge.getBoundingClientRect();
      let el = badge.parentElement;
      while (el && el !== document.body) {
        const s = getComputedStyle(el);
        if (/(auto|scroll|hidden|clip)/.test(s.overflowX)) {
          const c = el.getBoundingClientRect();
          if (b.left < c.left - 0.5 || b.right > c.right + 0.5) out.push(`${badge.textContent} clipped by ${el.tagName}`);
        }
        el = el.parentElement;
      }
      if (b.width === 0 || b.left < 0 || b.right > window.innerWidth) out.push(`${badge.textContent} outside viewport`);
    }
    return { rows: rows.length, clipped: out };
  });
  assert.ok(clipped.rows > 0, "mobile Replace stage shows candidate rows");
  assert.deepEqual(clipped.clipped, [], `mobile verdict badges clipped: ${clipped.clipped.join("; ")}`);
  await shot("mobile-3-replace.png", true);
  await stage("Verify");
  await page.getByTestId("export-cert-btn").click();
  await page.getByTestId("export-cert-result").waitFor({ timeout: 15000 });
  await page.getByTestId("verify-cert-btn").click();
  await page.getByTestId("verification-result-card").waitFor({ timeout: 15000 });
  assert.ok(await noSideScroll(), "mobile Verify stage must not scroll sideways");
  await page.waitForTimeout(600);
  await shot("mobile-4-verify.png", true);

  assert.equal(pageErrors.length, 0, `Unexpected page errors: ${pageErrors.join("; ")}`);
  console.log(
    `PASS: Canonical real-store FastAPI (public_mode=1) + Vite + Browser WASM E2E test succeeded (api :${API_PORT}, web :${WEB_PORT}).`,
  );
} finally {
  if (browser) await browser.close();
  stopAll();
}
process.exit(0);
