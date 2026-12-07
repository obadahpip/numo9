import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { expect, test } from "@playwright/test";

import { flatten, keyMatchers, keysInText } from "../src/i18n/screenshotKeys";

/**
 * X-01-T24 — screenshot context for translators: walks every app route segment
 * (src/i18n/routeNamespaces.json → /o/acme/<module>/<screen>, /console/…, /account/…) in the
 * pseudo-locale en-XA, takes a full-page screenshot and records which message keys each page
 * shows (src/i18n/screenshotKeys.ts). Output (not committed):
 *   build/i18n/screenshots/<route>.png
 *   build/i18n/screenshots/manifest.json  {routes: [{route, png, keys}], coverage}
 * Then `python scripts/i18n/upload_screenshots.py` attaches them to the keys in the TMS.
 * Run with `node --experimental-strip-types scripts/i18n/screenshot_context.ts` (repo root).
 */
const ROOT = fileURLToPath(new URL("../..", import.meta.url));
const OUT = `${ROOT}build/i18n/screenshots`;
const english = flatten(
  JSON.parse(
    readFileSync(fileURLToPath(new URL("../messages/en-CA.json", import.meta.url)), "utf8"),
  ),
);
const segments = Object.keys(
  (
    JSON.parse(
      readFileSync(
        fileURLToPath(new URL("../src/i18n/routeNamespaces.json", import.meta.url)),
        "utf8",
      ),
    ) as { segments: Record<string, string> }
  ).segments,
);
const ROUTES = segments.map((segment) =>
  segment.startsWith("o/") || segment === "o" ? `/o/acme${segment.slice(1)}` : `/${segment}`,
);
const matchers = keyMatchers(english);
const found: { route: string; png: string; keys: string[] }[] = [];

test.describe("@i18n-screenshots context capture", () => {
  test.describe.configure({ mode: "serial" });
  test.use({ viewport: { width: 1280, height: 900 } });

  for (const route of ROUTES) {
    test(route, async ({ page, context, baseURL }) => {
      await context.addCookies([{ name: "numo9_locale", value: "en-XA", url: baseURL! }]);
      await page.goto(route);
      await expect(page.locator("html")).toHaveAttribute("lang", "en-XA");
      await page.evaluate(() => document.fonts.ready);
      const text = await page.evaluate(() => {
        const names = [...document.querySelectorAll("[aria-label], [title], [placeholder], [alt]")]
          .flatMap((el) =>
            ["aria-label", "title", "placeholder", "alt"].map((a) => el.getAttribute(a)),
          )
          .filter(Boolean);
        return `${document.body.innerText}\n${names.join("\n")}\n${document.title}`;
      });
      const png = `${route.replace(/^\//, "").replaceAll("/", "_") || "home"}.png`;
      mkdirSync(OUT, { recursive: true });
      await page.screenshot({ path: `${OUT}/${png}`, fullPage: true });
      found.push({ route, png, keys: keysInText(text, matchers) });
    });
  }

  test.afterAll(() => {
    const covered = new Set(found.flatMap((r) => r.keys));
    const total = Object.keys(english).length;
    mkdirSync(OUT, { recursive: true });
    writeFileSync(
      `${OUT}/manifest.json`,
      `${JSON.stringify({ routes: found, coverage: { covered: covered.size, total } }, null, 1)}\n`,
    );
  });
});
