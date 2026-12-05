import { expect, test } from "@playwright/test";

import { FakeSheetsServer, LEAD_TAB, ORG, WORKBOOK_ID } from "../src/sheets/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

const ACCOUNTS = [
  { code: "1000", name: "Chequing", type: "asset", subtype: "bank", subtype_label: "Bank" },
  {
    code: "5000",
    name: "Rent",
    type: "expense",
    subtype: "operating_expense",
    subtype_label: "Operating expense",
  },
].map((a, i) => ({
  ...a,
  id: `acc-${i}`,
  depth: 1,
  has_children: false,
  system_role: "",
  is_bank: i === 0,
}));

/**
 * L-02-T07 acceptance: a formula inserted with "Insert ledger value" evaluates — the dialog writes
 * =GL(…) into the active cell, autosave sends it and the server's value is shown (here the
 * in-memory FakeSheetsServer; the real evaluation is tested in backend/tests/
 * test_sheets_ledger_functions.py and test_sheets_ledger_refresh.py).
 */
test("an inserted ledger formula evaluates", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-05T10:00:00"));
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.route(`**/api/v1/o/${ORG}/accounts?status=all`, (route) =>
    route.fulfill({ json: { results: ACCOUNTS, count: ACCOUNTS.length } }),
  );
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await grid.locator('[data-cell="1:5"]').click(); // F2

  await page.getByRole("button", { name: "Insert ledger value" }).click();
  const dialog = page.getByRole("dialog", { name: "Insert ledger value in F2" });
  await dialog.getByRole("combobox", { name: "Account" }).fill("rent");
  await page.getByRole("option", { name: /5000 · Rent/ }).click();
  await dialog.getByRole("radio", { name: "Tax book" }).click();
  await expect(dialog.getByText('=GL("5000","2026-01-01","2026-12-31","tax")')).toBeVisible();
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Insert" }).click();

  await expect(grid.locator('[data-cell="1:5"]')).toHaveText("$2,400.00", { timeout: 5000 });
  await expect(grid.locator('[data-cell="1:5"]')).toHaveAccessibleDescription(/Ledger value/);
  expect(JSON.stringify(server.tabs.get(LEAD_TAB)!.cells.F2)).toContain("GL(");
});

/**
 * L-02-T08 acceptance: clicking through from a GL cell opens the Account transactions report
 * filtered on the cell's account, period and book.
 */
test("a GL cell drills to the filtered Account transactions report", async ({ page }) => {
  const server = new FakeSheetsServer();
  server.tabs.get(LEAD_TAB)!.cells.F2 = {
    f: '=GL("5000","2026-01-01","2026-12-31","tax")',
    v: 2400,
    z: "currency",
  };
  await mockSheets(page, server);
  await page.route(`**/api/v1/o/${ORG}/reports**`, (route) =>
    route.fulfill({ status: 404, json: { detail: "Not found." } }),
  );
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await grid.locator('[data-cell="1:5"]').click();
  await page.getByRole("link", { name: "Open the transactions behind F2 (5000)" }).click();
  await expect(page).toHaveURL(
    new RegExp(
      `/o/${ORG}/reports/account-transactions\\?account=5000&date_to=2026-12-31&date_from=2026-01-01&book=tax$`,
    ),
  );
});

/**
 * L-02-T09 acceptance: posting a journal marks the ledger cells stale (the sheet asks
 * ledger-status every 30 s and when the window gets focus); Refresh all brings the new values.
 */
test("posting a journal marks ledger cells stale until Refresh all", async ({ page }) => {
  const server = new FakeSheetsServer();
  const formula = '=GL("5000","2026-01-01","2026-12-31")';
  server.tabs.get(LEAD_TAB)!.cells.F2 = { f: formula, v: 2400, z: "currency" };
  await mockSheets(page, server);
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const cell = page.getByRole("grid", { name: "Lead schedule" }).locator('[data-cell="1:5"]');
  await expect(cell).toHaveText("$2,400.00");

  server.post({ [formula]: 2410 }); // a journal is posted to account 5000
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  const banner = page.locator("[data-ledger-stale]");
  await expect(banner).toHaveText(/1 ledger cell is out of date/);
  await expect(cell).toHaveAccessibleDescription(/Out of date — Refresh all/);
  await expectAccessible(page);

  await banner.getByRole("button", { name: "Refresh all" }).click();
  await expect(cell).toHaveText("$2,410.00");
  await expect(banner).toHaveCount(0);
});
