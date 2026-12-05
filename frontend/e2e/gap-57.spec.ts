import { expect, test, type Page } from "@playwright/test";

import { ACCOUNTS, ADJUSTMENTS, CATEGORIES, TB } from "../src/reports/adjusted/fixtures";
import { mockCsrf } from "./auth-helpers";

/**
 * K-10-T09 — gap-57 (docs/xero_teardown.md, REFINED books): the trial balance is sorted by account
 * code with Opening · Debits · Credits · Closing, then the proposed-adjustment columns and the
 * Adjusted balance. Xero's trial balance has neither the period columns nor adjustments. The
 * data side is backend/tests/test_adjustments_gap57.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

async function serve(page: Page) {
  await mockCsrf(page);
  await page.route("**/api/v1/o/acme/reports/adjusted-tb*", (r) => r.fulfill({ json: TB }));
  await page.route("**/api/v1/o/acme/reports/proposed-adjustments", (r) =>
    r.fulfill({ json: { results: ADJUSTMENTS } }),
  );
  await page.route("**/api/v1/o/acme/accounts?*", (r) =>
    r.fulfill({ json: { count: ACCOUNTS.length, results: ACCOUNTS } }),
  );
  await page.route("**/api/v1/o/acme/tax-adjustment-categories", (r) =>
    r.fulfill({ json: { results: CATEGORIES } }),
  );
}

test("gap-57: sorted TB with opening / movement / closing and the adjusted columns", async ({
  page,
}) => {
  await serve(page);
  await page.goto("/o/acme/reports/adjusted-trial-balance");
  const table = page.getByRole("table", { name: /Adjusted trial balance/ });
  await expect(table.getByRole("columnheader")).toHaveText([
    "Account",
    "Opening",
    "Debits",
    "Credits",
    "Closing",
    "Adjustments",
    "Adj. Dr",
    "Adj. Cr",
    "Adjusted Dr",
    "Adjusted Cr",
  ]);
  const codes = await table
    .locator("tbody tr[data-row]")
    .evaluateAll((rows) =>
      rows.map((row) => (row.getAttribute("data-row") ?? "").replace("account:", "")),
    );
  expect(codes).toEqual([...codes].sort());
  expect(codes[0]).toBe("1000"); // assets first, not expenses
  const petty = table.locator('[data-row="account:1000"]');
  await expect(petty).toContainText("($994.17)"); // closing: a credit balance
  await expect(petty.getByRole("button", { name: "Open AJE-1" })).toBeVisible();
  await expect(table.locator('[data-row="account:5590"]')).toContainText("$180.00"); // adjusted
  await expect(page.locator("[data-check]")).toHaveAttribute("data-check", "balanced");
});
