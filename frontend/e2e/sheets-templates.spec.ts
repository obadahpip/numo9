import { expect, test } from "@playwright/test";

import {
  COPY_WORKBOOK_ID,
  FakeSheetsServer,
  NEW_WORKBOOK_ID,
  ORG,
  WORKBOOK_ID,
} from "../src/sheets/fixtures";
import { expectAccessible } from "./auth-helpers";
import { mockSheets } from "./sheets-helpers";

/**
 * L-03-T08: the template gallery creates a sheet for a period, and Restore as a copy works (the
 * in-memory FakeSheetsServer stands for the API; the real one is tested in
 * backend/tests/test_sheets_templates_instantiate.py and test_sheets_versions.py).
 */
test("new sheet from a template for a month and book", async ({ page }) => {
  await page.clock.setFixedTime(new Date("2026-12-05T10:00:00"));
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.goto(`/o/${ORG}/accounting/sheets/templates`);
  await expect(page.getByRole("group", { name: "Show templates" })).toContainText("Built-in 2");
  await page.getByRole("button", { name: /Bank reconciliation/ }).click();
  const panel = page.getByRole("complementary", { name: "Bank reconciliation" });
  await panel.getByLabel("Month").fill("2026-11");
  await panel.getByRole("radio", { name: "Tax book" }).click();
  await expectAccessible(page);
  await panel.getByRole("button", { name: "Create sheet" }).click();
  await expect(page).toHaveURL(new RegExp(`/accounting/sheets/${NEW_WORKBOOK_ID}$`));
  expect(server.instantiated[0]!.body).toEqual({
    period_start: "2026-11-01",
    period_end: "2026-11-30",
    book: "tax",
  });
});

test("restore a version as a copy", async ({ page }) => {
  const server = await mockSheets(page, new FakeSheetsServer());
  await page.goto(`/o/${ORG}/accounting/sheets/${WORKBOOK_ID}`);
  await page.getByRole("button", { name: "Versions" }).click();
  const panel = page.getByRole("complementary", { name: "Versions" });
  await expect(panel).toContainText("v1 · Save point — Dana Lee");
  await panel
    .locator('[data-version="1"]')
    .getByRole("button", { name: "Restore as a copy" })
    .click();
  await expect(panel).toContainText("Restored as a new sheet: Lead schedule — Dec 2026 (v1).");
  await panel.getByRole("link", { name: "Open the copy" }).click();
  await expect(page).toHaveURL(new RegExp(`/accounting/sheets/${COPY_WORKBOOK_ID}$`));
  expect(server.restored).toHaveLength(1);
});
