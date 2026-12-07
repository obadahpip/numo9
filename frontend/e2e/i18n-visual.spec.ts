import { expect, test } from "@playwright/test";

import { findLayoutProblems } from "../../packages/ui/e2e/clipping";

import { I18N_SCREENS } from "./i18n-screens";

/**
 * X-01-T18 — localisation visual regression: the top 40 screens in the pseudo-locale en-XA
 * (+30 % accented text) and in French, at desktop and phone width. Each page must hold the long
 * text — no horizontal scroll, no text cut off without its full version (title / aria-label) —
 * and match its approved baseline screenshot.
 *
 * Baselines: e2e/__screenshots__/i18n-visual.spec.ts/<locale>-<screen>-<width>.png (Linux +
 * Chromium + Inter, the `visual` CI job); regenerate with the "Visual baselines" workflow or
 *   pnpm --filter @numo9/frontend exec playwright test e2e/i18n-visual.spec.ts --update-snapshots
 * and review the PNGs in the pull request (approval = merging them).
 */
const LOCALES = ["en-XA", "fr-CA"] as const;
const WIDTHS = [
  { width: 1280, height: 800 },
  { width: 360, height: 740 },
] as const;
const FIXED_NOW = new Date("2026-10-26T14:00:00-04:00");

test.describe("@i18n-visual screens", () => {
  test("covers 40 screens", () => {
    expect(I18N_SCREENS).toHaveLength(40);
    expect(new Set(I18N_SCREENS.map((s) => s.path)).size).toBe(40);
  });

  for (const locale of LOCALES) {
    for (const viewport of WIDTHS) {
      test.describe(`${locale} ${viewport.width} px`, () => {
        test.use({ viewport });

        for (const screen of I18N_SCREENS) {
          test(screen.path, async ({ page, context, baseURL }) => {
            await context.addCookies([{ name: "numo9_locale", value: locale, url: baseURL! }]);
            await page.clock.setFixedTime(FIXED_NOW);
            await page.goto(screen.path);
            await expect(page.locator("html")).toHaveAttribute("lang", locale);
            await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
            await page.evaluate(() => document.fonts.ready);
            expect(await page.locator("body").evaluate(findLayoutProblems)).toEqual([]);
            await expect(page).toHaveScreenshot(`${locale}-${screen.name}-${viewport.width}.png`, {
              fullPage: true,
            });
          });
        }
      });
    }
  }
});
