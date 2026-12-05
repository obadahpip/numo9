import { expect, test } from "@playwright/test";

import { FakeSheetsServer, NEW_WORKBOOK_ID, ORG, WORKBOOK_ID } from "../src/sheets/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

/**
 * L-04-T05: import an Excel file from the sheets list (report dialog of unsupported formulas) and
 * export a sheet to Excel. The in-memory FakeSheetsServer stands for the API; the real import,
 * report and export are tested in backend/tests/test_sheets_xlsx_*.py.
 */
test("import an Excel workbook and read the report", async ({ page }) => {
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.route(`**/api/v1/o/${ORG}/sheets?**`, (route) =>
    route.fulfill({ json: { results: [], count: 0, tags: [], templates: [] } }),
  );
  await page.goto(`/o/${ORG}/accounting/sheets`);
  await page.getByLabel("Excel file to import").setInputFiles({
    name: "Lead schedule FY2026.xlsx",
    mimeType: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    buffer: Buffer.from("PK fake workbook"),
  });
  const dialog = page.getByRole("dialog", { name: "Imported: Lead schedule FY2026" });
  await expect(dialog).toContainText("2 formulas can't be calculated in Numo9");
  await expect(dialog.getByRole("row")).toHaveCount(3);
  await expectAccessible(page);
  await dialog.getByRole("link", { name: "Open the sheet" }).click();
  await expect(page).toHaveURL(new RegExp(`/accounting/sheets/${NEW_WORKBOOK_ID}$`));
  expect(server.imports).toBe(1);
});

test("export a sheet to Excel", async ({ page }) => {
  await mockSheets(page, new FakeSheetsServer());
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  const link = page.getByRole("link", { name: "Export to Excel" });
  await expect(link).toHaveAttribute("href", `/api/v1/o/${ORG}/sheets/${WORKBOOK_ID}/export`);
  await expect(link).toHaveAttribute("download", "");
});
