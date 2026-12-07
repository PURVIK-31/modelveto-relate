import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { resolve } from "node:path";
import { chromium } from "playwright";
import { resolvePort, startManaged, stopAll, viteArgs, waitForHttp } from "./harness.mjs";

const port = await resolvePort("MODELVETO_LANDING_PORT");
const url = `http://127.0.0.1:${port}`;
const shots = resolve("test-results", "screenshots");
await mkdir(shots, { recursive: true });
const server = startManaged("npx", viteArgs("preview", port));
const browserOptions = {
  channel: process.env.MODELVETO_CHROMIUM_CHANNEL || (process.platform === "win32" ? "msedge" : undefined),
};
const labels = ["Artifact", "Fine-tune", "Foundation"];
const pins = ["a943905f9d0fe4bb21beaca5702b9e75cd9e16ba",
  "74f1e86e74e2f2d23176df07281d66eb5ba2b16a", "9213176726f574b556790deb65791e0c5aa438b6"];

async function checkStage(page, step) {
  await page.locator(`.landing-art[data-stage="${step}"]`).waitFor();
  assert.equal(await page.getByRole("button", { name: labels[step], exact: true }).getAttribute("aria-pressed"), "true");
  const card = page.locator(".landing-evidence[data-active='true']");
  const href = await card.getByRole("link", { name: /Model card/ }).getAttribute("href");
  assert.match(href, new RegExp(`/blob/${pins[step]}/README\\.md$`));
}

let browser;
try {
  await waitForHttp(url, server);
  browser = await chromium.launch({ ...browserOptions, args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
  const page = await browser.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));

  for (const width of [320, 390, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: width < 500 ? 844 : 900 });
    await page.goto(url);
    await page.evaluate(() => document.fonts.ready);
    assert.ok(await page.evaluate(() => [...document.fonts].some(
      ({ family, status }) => family.includes("Manrope Variable") && status === "loaded",
    )));
    await page.locator(".landing-art[data-rendered='true'] canvas").waitFor();
    await page.getByRole("button", { name: "Artifact", exact: true }).click();
    await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
    assert.equal(await page.getByText("BLOCK", { exact: true }).count(), 0);
    assert.equal(await page.getByText(/Recorded under/).count(), 0);
    assert.equal(await page.getByRole("button", { name: /tour|pause scene/i }).count(), 0);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth === window.innerWidth));
    const primary = await page.getByRole("link", { name: "Start now" }).first().boundingBox();
    assert.ok(primary.y >= 0 && primary.y + primary.height <= page.viewportSize().height);
    if ([390, 1440].includes(width)) {
      await page.screenshot({ path: resolve(shots, `lineage-copper-${width}.png`), fullPage: true, animations: "disabled" });
    }

    await page.getByRole("link", { name: "Explore the audit" }).click();
    assert.equal(new URL(page.url()).hash, "#example");
    assert.equal(await page.evaluate(() => document.activeElement?.id), "example");
    const slider = page.getByRole("slider", { name: "Trace the ancestry" });
    if (width > 600) await slider.focus();
    for (let step = 0; step < labels.length; step++) {
      if (step && width > 600) await page.keyboard.press("ArrowRight");
      if (step && width <= 600) await page.getByRole("button", { name: labels[step], exact: true }).click();
      await checkStage(page, step);
    }

    if (width === 1440) {
      await page.getByRole("button", { name: "Artifact", exact: true }).click();
      const canvas = page.locator(".landing-art canvas");
      const size = await canvas.boundingBox();
      await canvas.click({ position: { x: size.width * .51, y: size.height * .74 } });
      await checkStage(page, 2);
      await page.getByRole("button", { name: "Fine-tune", exact: true }).click();
      await page.getByRole("button", { name: "Artifact", exact: true }).click();
      await checkStage(page, 0);
      const beforeTransition = await canvas.screenshot();
      await page.getByRole("button", { name: "Foundation", exact: true }).click();
      await checkStage(page, 2);
      await page.waitForTimeout(4200);
      let settledFrame = await canvas.screenshot();
      assert.ok(!settledFrame.equals(beforeTransition), "selection should update the scene");
      let settled = false;
      for (let attempt = 0; attempt < 5 && !settled; attempt++) {
        const nextFrame = await canvas.screenshot();
        settled = nextFrame.equals(settledFrame);
        settledFrame = nextFrame;
      }
      assert.ok(settled, "the scene should come to rest");
      await page.locator("#example").screenshot({ path: resolve(shots, "lineage-copper-foundation.png"), animations: "disabled" });
    }
    await page.getByRole("link", { name: "Start now" }).first().click();
    await page.waitForURL("**/app");
    await page.getByTestId("run-audit-btn").waitFor();
    assert.equal(await page.locator(".landing-art canvas").count(), 0);
    console.log(`${width}px: stage controls, pinned sources, layout and workspace navigation passed`);
  }
  assert.deepEqual(errors, []);

  const auto = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await auto.goto(url);
  await checkStage(auto, 0);
  const canvas = auto.locator(".landing-art[data-rendered='true'] canvas");
  await canvas.waitFor();
  const initialAngle = await canvas.screenshot();
  await auto.waitForTimeout(350);
  assert.ok(!(await canvas.screenshot()).equals(initialAngle), "the model should turn slightly on entry");
  await checkStage(auto, 1);
  await checkStage(auto, 2);
  assert.equal(await auto.locator(".landing-floating-note [data-active=true] p").textContent(),
    "The upstream model and license");
  await checkStage(auto, 0);
  await checkStage(auto, 1);
  await auto.getByRole("button", { name: "Foundation", exact: true }).click();
  await auto.waitForTimeout(1750);
  await checkStage(auto, 2);
  console.log("Automatic walkthrough loops through Artifact again and stops on manual selection");
  await auto.close();

  const phone = await browser.newContext({ viewport: { width: 390, height: 844 }, isMobile: true,
    hasTouch: true, reducedMotion: "reduce" });
  const touch = await phone.newPage();
  await touch.goto(url);
  await touch.evaluate(() => document.fonts.ready);
  await checkStage(touch, 0);
  const evidence = touch.locator(".landing-evidence-rail");
  await evidence.evaluate((element) => element.scrollIntoView({ block: "center", behavior: "instant" }));
  const viewport = await evidence.boundingBox();
  const cdp = await phone.newCDPSession(touch);
  const x = Math.round(viewport.x + viewport.width * .85);
  const y = Math.round(viewport.y + viewport.height / 2);
  await cdp.send("Input.dispatchTouchEvent", { type: "touchStart", touchPoints: [{ x, y }] });
  for (let frame = 1; frame <= 14; frame++) {
    await cdp.send("Input.dispatchTouchEvent", { type: "touchMove",
      touchPoints: [{ x: Math.round(x - frame * viewport.width * .048), y }],
    });
    await touch.waitForTimeout(16); // pace the drag to avoid introducing fling velocity
  }
  await cdp.send("Input.dispatchTouchEvent", { type: "touchEnd", touchPoints: [] });
  await checkStage(touch, 1);
  console.log("390px: touch swipe advances the evidence and 3D selection");
  await browser.close();

  browser = await chromium.launch({ ...browserOptions, args: ["--disable-webgl"] });
  const fallback = await browser.newPage({ reducedMotion: "reduce" });
  await fallback.goto(url);
  await fallback.locator(".landing-art-fallback").waitFor();
  await fallback.getByRole("slider", { name: "Trace the ancestry" }).focus();
  await fallback.keyboard.press("End");
  await checkStage(fallback, 2);
  assert.equal(await fallback.locator(".landing-art canvas").count(), 0);
  console.log("WebGL disabled and reduced motion: CSS fallback and evidence controls passed");
} finally {
  await browser?.close();
  stopAll();
}
