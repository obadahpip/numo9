import { expect, test } from "@playwright/test";

import { checkHreflang, type PageTags } from "../../src/web/seo/hreflangCheck";

import { WEBSITE_PAGES } from "./fixtures/pages";

/**
 * X-03-T03 — hreflang checker on the rendered site: every page of the fixture list (both
 * languages) is read for its canonical, hreflang alternates and robots meta, then the same rules
 * as the unit test run over all of them together (reciprocity across pages) → 0 errors.
 */
test("hreflang and canonical tags: 0 errors across both languages", async ({ page }) => {
  const pages: PageTags[] = [];
  for (const path of WEBSITE_PAGES.filter((p) => !p.includes("no-such-page"))) {
    const response = await page.goto(path);
    if (!response || response.status() >= 400) continue;
    const read = await page.evaluate(() => ({
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href") ?? null,
      alternates: Object.fromEntries(
        Array.from(document.querySelectorAll('link[rel="alternate"][hreflang]')).map((l) => [
          l.getAttribute("hreflang") ?? "",
          l.getAttribute("href") ?? "",
        ]),
      ),
      robots: document.querySelector('meta[name="robots"]')?.getAttribute("content") ?? "",
    }));
    pages.push({
      url: new URL(page.url()).pathname,
      canonical: read.canonical,
      alternates: read.alternates,
      // staging/dev say noindex everywhere: judge the tags as production would
      indexable: !read.robots.includes("noindex") || process.env.NUMO9_SITE_ENV !== "production",
    });
  }
  expect(pages.length).toBeGreaterThan(5);
  expect(checkHreflang(pages)).toEqual([]);
});
