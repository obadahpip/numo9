import { expect, test } from "@playwright/test";

import { FakeSheetsServer, ORG, WORKBOOK_ID } from "../src/sheets/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

/**
 * L-03-T06 acceptance: a sheet of a locked GL period is read-only with the unlock hint (the real
 * API enforcement — every change 409 sheets.workbook.locked — is tested in
 * backend/tests/test_sheets_period_lock.py).
 */
test("a locked-period sheet is read-only with the unlock hint", async ({ page }) => {
  const server = new FakeSheetsServer();
  server.workbook = {
    ...server.workbook,
    read_only: true,
    lock: {
      kind: "lock",
      date: "2026-12-31",
      message:
        "The General ledger lock date is 2026-12-31 (everyone): changes dated on or before it are refused.",
    },
  };
  await mockSheets(page, server);
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const banner = page.locator("[data-period-lock]");
  await expect(banner).toContainText("Read-only: this sheet's period is locked.");
  await expect(banner.getByRole("link", { name: "Open lock dates" })).toHaveAttribute(
    "href",
    `/o/${ORG}/settings/lock-dates`,
  );
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await grid.locator('[data-cell="1:3"]').click();
  await page.keyboard.type("999");
  await page.keyboard.press("Enter");
  await expect(grid.locator('[data-cell="1:3"]')).not.toHaveText("999");
  expect(server.patches).toHaveLength(0);
  await expectAccessible(page);
});
