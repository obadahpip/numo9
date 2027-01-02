import { expect, test, type Page } from "@playwright/test";

import { auditLabels, blocking, describeFindings, runAxe } from "../../../packages/ui/e2e/a11y";

import { WEBSITE_PAGES } from "./fixtures/pages";

/**
 * Q-01-T23 — accessibility pass, WCAG 2.1 AA, on every website page: axe (WCAG 2.0 / 2.1 A + AA
 * and best practices) with no finding at all on desktop and 0 serious / critical at phone width,
 * landmarks,
 * one h1, the hidden-label audit, alt text, labelled form fields, a visible focus indicator on
 * every Tab stop in order, and reduced motion honoured.
 */
async function landmarks(page: Page) {
  await expect(page.locator("main")).toHaveCount(1);
  await expect(page.locator("main#main")).toHaveAttribute("tabindex", "-1");
  await expect(page.getByRole("banner")).toHaveCount(1);
  await expect(page.getByRole("contentinfo")).toHaveCount(1);
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
  // every navigation landmark has a name when there is more than one
  const unnamed = await page
    .locator("nav")
    .evaluateAll(
      (navs) =>
        navs.filter((n) => !n.getAttribute("aria-label") && !n.getAttribute("aria-labelledby"))
          .length,
    );
  expect(unnamed).toBe(0);
}

/** Load and wait for the rendered page (a 404 under /en streams its content in after `load`). */
async function open(page: Page, path: string) {
  await page.goto(path);
  await page.locator("main#main").waitFor();
}

for (const path of WEBSITE_PAGES) {
  test(`a11y desktop: ${path}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await open(page, path);
    // desktop: no axe finding at all, moderate and minor included (heading order, unique
    // landmarks …), not only the serious / critical ones the acceptance names
    const findings = await runAxe(page);
    expect(findings, describeFindings(findings)).toEqual([]);
    await landmarks(page);
    expect(await auditLabels(page)).toEqual([]);
    // alt text on every image (empty only for decorative ones, which axe checks for role)
    expect(await page.locator("img:not([alt])").count()).toBe(0);
    // every form control has an accessible name
    const unlabelled = await page.locator("input:not([type=hidden]), select, textarea").evaluateAll(
      (els) =>
        els.filter((el) => {
          const input = el as HTMLInputElement;
          return !(
            input.labels?.length ||
            el.getAttribute("aria-label") ||
            el.getAttribute("aria-labelledby")
          );
        }).length,
    );
    expect(unlabelled).toBe(0);
  });

  test(`a11y phone: ${path}`, async ({ page }) => {
    await page.setViewportSize({ width: 375, height: 812 });
    await open(page, path);
    const findings = blocking(await runAxe(page));
    expect(findings, describeFindings(findings)).toEqual([]);
  });
}

for (const path of [
  "/en",
  "/en/products/payroll",
  "/en/pricing",
  "/en/contact",
  "/en/start/trial",
]) {
  test(`focus order: skip link first, every stop visibly focused — ${path}`, async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 900 });
    await open(page, path);
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Skip to main content" })).toBeFocused();
    let previous = { top: -Infinity, left: -Infinity };
    let backwards = 0;
    for (let i = 0; i < 25; i++) {
      const stop = await page.evaluate(() => {
        const el = document.activeElement as HTMLElement | null;
        if (!el || el === document.body) return null;
        const style = getComputedStyle(el);
        const rect = el.getBoundingClientRect();
        return {
          tag: el.tagName,
          text: (el.textContent ?? "").trim().slice(0, 40),
          indicator:
            (style.outlineStyle !== "none" && parseFloat(style.outlineWidth) >= 2) ||
            style.boxShadow !== "none",
          visible: rect.width > 0 && rect.height > 0,
          top: rect.top + window.scrollY,
          left: rect.left,
        };
      });
      if (stop === null) break;
      expect(stop.visible, `${stop.tag} "${stop.text}" is visible`).toBe(true);
      expect(stop.indicator, `${stop.tag} "${stop.text}" shows focus`).toBe(true);
      // reading order: the page is never walked bottom-to-top, unless to the next column (the
      // stage beside the four answers, the columns of the footer)
      if (stop.top < previous.top - 120 && stop.left <= previous.left) backwards += 1;
      previous = stop;
      await page.keyboard.press("Tab");
    }
    expect(backwards).toBe(0);
  });
}

test("skip link moves focus into the main content", async ({ page }) => {
  await page.goto("/en/about");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.locator("main#main")).toBeFocused();
});

test("reduced motion: no transition or animation runs", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/en/demo");
  const durations = await page
    .locator("a, button, [class*='transition'], [class*='animate']")
    .evaluateAll((els) =>
      els.map((el) => {
        const s = getComputedStyle(el);
        return Math.max(
          ...`${s.transitionDuration},${s.animationDuration}`
            .split(",")
            .map((d) => parseFloat(d) * (d.trim().endsWith("ms") ? 1 : 1000)),
        );
      }),
    );
  expect(Math.max(...durations)).toBeLessThanOrEqual(1);
});
