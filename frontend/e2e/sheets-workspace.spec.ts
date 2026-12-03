import { expect, test } from "@playwright/test";

import { FakeSheetsServer, LEAD_TAB, ORG, WORKBOOK_ID } from "../src/sheets/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

/**
 * L-01-T12 acceptance: tabs, freeze panes and cell comments persist after a reload — saved through
 * the sheets API (here the in-memory FakeSheetsServer; the real API is tested in
 * backend/tests/test_sheets_api.py) and shown again when the page loads.
 */
test("tabs, freeze panes and comments persist after reload", async ({ page }) => {
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const grid = page.getByRole("grid", { name: "Lead schedule" });
  await expect(grid).toBeVisible();

  // freeze row 1 and column A
  await page.getByRole("combobox", { name: "Freeze" }).selectOption("row");
  await page.getByRole("combobox", { name: "Freeze" }).selectOption("col");
  await expect(page.getByText("1 row · 1 column frozen")).toBeVisible();

  // a comment on D2 (Shift+F2)
  await grid.locator('[data-cell="1:3"]').click();
  await page.keyboard.press("Shift+F2");
  const dialog = page.getByRole("dialog", { name: "Comment on D2" });
  await dialog.getByRole("textbox", { name: "Comment" }).fill("Ties to the bank rec");
  await dialog.getByRole("button", { name: "Save" }).click();

  // a new tab, renamed
  await page.getByRole("button", { name: "Add tab" }).click();
  await page.getByRole("tab", { name: "Sheet3" }).dblclick();
  await page.getByRole("textbox", { name: "Tab name" }).fill("AR detail");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("tab", { name: "AR detail" })).toHaveAttribute(
    "aria-selected",
    "true",
  );
  await expect
    .poll(() => JSON.stringify(server.tabs.get(LEAD_TAB)!.cells.D2), { timeout: 5000 })
    .toContain("Ties to the bank rec");

  await page.reload();
  await expect(page.getByRole("tab")).toHaveText(["Lead schedule", "Rates", "AR detail"]);
  await page.getByRole("tab", { name: "Lead schedule" }).click();
  const again = page.getByRole("grid", { name: "Lead schedule" });
  await expect(page.getByText("1 row · 1 column frozen")).toBeVisible();
  // the frozen row stays in place while the sheet scrolls
  await again.evaluate((el) => (el.scrollTop = 2000));
  await expect(again.locator('[data-cell="0:0"]')).toBeVisible();
  await expect(again.locator('[data-cell="0:0"]')).toHaveText("Account");
  await again.evaluate((el) => (el.scrollTop = 0));
  await expect(again.locator('[data-cell="1:3"]')).toHaveAccessibleDescription(
    "Ties to the bank rec",
  );
  await expectAccessible(page);
});
