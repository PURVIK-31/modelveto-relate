import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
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

// Port: MODELVETO_BROWSER_TEST_PORT, or a free port chosen at run time.
const PORT = await resolvePort("MODELVETO_BROWSER_TEST_PORT");
const URL = `http://127.0.0.1:${PORT}/`;

const server = startManaged(NPX, viteArgs("preview", PORT));
await waitForHttp(URL, server);
const browser = await launchBrowser();

try {
  const page = await browser.newPage();
  const pageErrors = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  // 0. Landing page at "/" explains the tool; "Start now" opens the workspace at /app
  await page.goto(URL, { waitUntil: "networkidle" });
  await page
    .getByRole("heading", { level: 1, name: /Trust the lineage, not the label/i })
    .waitFor({ timeout: 5000 });
  const shots = resolve(process.cwd(), "test-results/screenshots");
  mkdirSync(shots, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.waitForTimeout(500);
  await page.screenshot({ path: resolve(shots, "landing-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: resolve(shots, "landing-mobile.png"), fullPage: true });
  assert.ok(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth),
    "landing page must not scroll sideways on mobile",
  );
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.getByRole("link", { name: "Start now" }).first().click();
  await page.waitForURL(/\/app$/, { timeout: 5000 });
  await page.getByTestId("run-audit-btn").waitFor({ timeout: 5000 });

  // 1. Live mode defaults honestly without fake verdicts
  await page.getByText("No evaluation yet").waitFor({ timeout: 5000 });

  // 2. Switch to Real Evidence + WASM mode (OneLLM lead case)
  await page
    .getByRole("button", { name: "Real evidence", exact: true })
    .click();
  await page
    .getByTestId("real-evidence-not-evaluated")
    .waitFor({ timeout: 5000 });

  // 3. Run real @relate/relate-wasm Web Worker queries on OneLLM snapshot
  await page.getByTestId("wasm-run-query-btn").click();
  await page
    .locator('[data-testid="wasm-status-badge"]', { hasText: "status: ready" })
    .waitFor({ timeout: 15000 });

  const ancestryText = await page
    .getByTestId("wasm-ancestry-results")
    .innerText();
  assert.match(ancestryText, /meta-llama\/Llama-3\.2-1B-Instruct/);
  assert.match(ancestryText, /hop 2 \[quantized → finetune\]/);

  const isolationText = await page
    .getByTestId("wasm-isolation-result")
    .innerText();
  assert.match(
    isolationText,
    /isolated_scenario_copy verified: baseline=3 nodes, sim=4 nodes/,
  );

  // 4. Test error propagation in Chromium Web Worker
  await page.getByTestId("wasm-test-error-btn").click();
  await page.getByTestId("wasm-error-result").waitFor({ timeout: 5000 });
  const errText = await page.getByTestId("wasm-error-result").innerText();
  assert.match(errText, /ParameterMissing/i);

  // 5. Test worker termination and clean re-initialization
  await page.getByTestId("wasm-terminate-btn").click();
  await page
    .locator('[data-testid="wasm-status-badge"]', {
      hasText: "status: terminated",
    })
    .waitFor({ timeout: 5000 });

  await page.getByTestId("wasm-run-query-btn").click();
  await page
    .locator('[data-testid="wasm-status-badge"]', { hasText: "status: ready" })
    .waitFor({ timeout: 15000 });

  // 6. Switch to DeepSeek-Llama discrepancy case
  await page
    .getByLabel("Select real evidence case")
    .selectOption("real-deepseek-llama-discrepancy");
  await page
    .getByText(/CONFLICT: Model card claims llama3\.1 while GGUF header/i)
    .waitFor({ timeout: 5000 });

  // 7. Switch to SYNTHETIC FIXTURE mode and verify explicit labeling
  await page
    .getByRole("button", { name: "Synthetic fixture", exact: true })
    .click();
  await page
    .getByRole("region", { name: /Synthetic fixture notice/i })
    .waitFor({ timeout: 5000 });
  await page.getByRole("button", { name: "Replace", exact: true }).click();
  await page.getByText(/Simulation Rollback Check/i).first().waitFor({ timeout: 5000 });

  assert.equal(
    pageErrors.length,
    0,
    `Unexpected page errors: ${pageErrors.join("; ")}`,
  );
  console.log("PASS: Chromium browser WASM + UI verification succeeded.");
} finally {
  await browser.close();
  stopAll();
}
process.exit(0);
