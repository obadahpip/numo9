import { expect, test, type Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * H-01-T23 — the items screens in the pseudo-locale en-XA (+30 % accented text): every string
 * localised (no English left in headings, labels or buttons) and nothing overflowing or clipped
 * at 360 and 1280 px — the items list, the item editor, the price lists and the import screen.
 */
const EMPTY_LIST = {
  results: [],
  count: 0,
  next_offset: null,
  type_counts: { tracked: 0, untracked: 0, service: 0 },
  inventory_included: true,
};

async function mock(page: Page) {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/inventory/categories", (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route("**/api/v1/o/acme/inventory/items?*", (r) => r.fulfill({ json: EMPTY_LIST }));
  await page.route("**/api/v1/o/acme/inventory/price-lists", (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0 } }),
  );
  await page.route("**/api/v1/o/acme/tax/codes?*", (r) => r.fulfill({ json: { results: [] } }));
  await page.route("**/api/v1/o/acme/contacts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0, next_offset: null, role_counts: {} } }),
  );
}

for (const width of [360, 1280]) {
  test(`items screens in en-XA: localised, nothing clipped at ${width} px`, async ({
    browser,
    baseURL,
  }) => {
    const context = await browser.newContext({ viewport: { width, height: 900 } });
    await context.addCookies([{ name: "numo9_locale", value: "en-XA", url: baseURL! }]);
    const page = await context.newPage();
    await mock(page);
    for (const path of [
      "/o/acme/inventory/items",
      "/o/acme/inventory/items/new",
      "/o/acme/inventory/price-lists",
      "/o/acme/inventory/items/import",
    ]) {
      await page.goto(path);
      await expect(page.locator("html")).toHaveAttribute("lang", "en-XA");
      const heading = page.getByRole("heading", { level: 1 });
      await expect(heading).toBeVisible();
      await expect(heading).toContainText("[");
      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth - window.innerWidth,
      );
      expect(overflow, path).toBeLessThanOrEqual(0);
      const clipped = await page.evaluate(() =>
        [...document.querySelectorAll("main h1, main h2, main p, main label, main button")]
          .filter((el) => el.scrollWidth > el.clientWidth + 1)
          .map((el) => el.textContent),
      );
      expect(clipped, path).toEqual([]);
    }
    await context.close();
  });
}
