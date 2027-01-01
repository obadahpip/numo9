import { expect, test } from "@playwright/test";

import { WEBSITE_PAGES } from "./fixtures/pages";

/**
 * Q-01-T22 — performance budgets of the website (Phase 4 §3.1): JavaScript < 170 kB compressed on
 * every marketing page, no layout shift (CLS < 0.05), fonts self-hosted WOFF2 subsets, images with
 * their size reserved. Measured in Chromium against `next start` (gzip as served), counting every
 * script the page loads up to its `load` event.
 */
const JS_BUDGET = 170 * 1024;
const CLS_BUDGET = 0.05;

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const w = window as unknown as { __cls: number };
    w.__cls = 0;
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries() as unknown as {
        value: number;
        hadRecentInput: boolean;
      }[]) {
        if (!entry.hadRecentInput) w.__cls += entry.value;
      }
    }).observe({ type: "layout-shift", buffered: true });
  });
});

for (const path of WEBSITE_PAGES) {
  test(`budgets: ${path}`, async ({ page }) => {
    const scripts: Promise<number>[] = [];
    const fonts: { url: string; size: Promise<number> }[] = [];
    let loaded = false;
    page.on("response", (response) => {
      if (loaded) return;
      const type = response.request().resourceType();
      const size = response
        .request()
        .sizes()
        .then((s) => s.responseBodySize);
      if (type === "script") scripts.push(size);
      if (type === "font") fonts.push({ url: response.url(), size });
    });
    await page.goto(path, { waitUntil: "load" });
    loaded = true;
    const js = (await Promise.all(scripts)).reduce((a, b) => a + b, 0);
    test.info().annotations.push({ type: "js", description: `${(js / 1024).toFixed(1)} kB` });
    expect(js, `JS on ${path}: ${(js / 1024).toFixed(1)} kB`).toBeLessThan(JS_BUDGET);

    for (const font of fonts) {
      expect(new URL(font.url).origin, "fonts are self-hosted").toBe(new URL(page.url()).origin);
      expect(font.url).toMatch(/\.woff2$/);
      expect(await font.size, font.url).toBeLessThan(30 * 1024);
    }
    // every image reserves its box (no shift when it arrives)
    const unsized = await page
      .locator("main img")
      .evaluateAll(
        (imgs) => imgs.filter((i) => !i.getAttribute("width") || !i.getAttribute("height")).length,
      );
    expect(unsized).toBe(0);

    await page.mouse.wheel(0, 20_000);
    await page.waitForTimeout(500);
    const cls = await page.evaluate(() => (window as unknown as { __cls: number }).__cls);
    test.info().annotations.push({ type: "cls", description: cls.toFixed(4) });
    expect(cls, `CLS on ${path}`).toBeLessThan(CLS_BUDGET);
  });
}

test("the website's two typefaces come from the subset files", async ({ page }) => {
  await page.goto("/en");
  const family = (selector: string) =>
    page
      .locator(selector)
      .first()
      .evaluate((element) => getComputedStyle(element).fontFamily);
  expect(await family("h1")).toContain("Radio Canada Big"); // titles
  expect(await family("main section p")).toMatch(/^"Radio Canada Ext"/); // text
  await page.evaluate(() => document.fonts.ready);
  const loaded = await page.evaluate(() =>
    [...document.fonts].filter((face) => face.status === "loaded").map((face) => face.weight),
  );
  // the two Latin files; the "Ext" faces only load on a page with a letter beyond English and French
  expect(loaded.sort()).toEqual(["300 700", "400 700"]);
});
