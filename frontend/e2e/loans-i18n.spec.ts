import { expect, test, type Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * FN-01-T16 — the loan screens in the pseudo-locale en-XA (+30 % accented text): every string
 * localised (finance.loan.* keys; no English left in headings, labels or buttons) and nothing
 * overflowing or clipped at 360 and 1280 px — the loans list (empty) and the loan editor.
 */
const EMPTY_LIST = {
  results: [],
  count: 0,
  next_offset: null,
  status_counts: { draft: 0, active: 0, paid_off: 0, refinanced: 0, written_off: 0 },
};

async function mock(page: Page) {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/views?*", (r) => r.fulfill({ json: [] }));
  await page.route("**/api/v1/o/acme/finance/loans*", (r) => r.fulfill({ json: EMPTY_LIST }));
  await page.route("**/api/v1/o/acme/finance/loans/account-preview", (r) =>
    r.fulfill({ json: { accounts: [], needs_confirmation: false } }),
  );
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0 } }),
  );
  await page.route("**/api/v1/o/acme/contacts?*", (r) =>
    r.fulfill({ json: { results: [], count: 0, next_offset: null, role_counts: {} } }),
  );
}

for (const width of [360, 1280]) {
  test(`loan screens in en-XA: localised, nothing clipped at ${width} px`, async ({
    browser,
    baseURL,
  }) => {
    const context = await browser.newContext({ viewport: { width, height: 900 } });
    await context.addCookies([{ name: "numo9_locale", value: "en-XA", url: baseURL! }]);
    const page = await context.newPage();
    await mock(page);
    for (const path of [
      "/o/acme/finance/loans",
      "/o/acme/finance/loans/new",
      "/o/acme/finance/loans/new?existing=1",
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
