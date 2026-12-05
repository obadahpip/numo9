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
