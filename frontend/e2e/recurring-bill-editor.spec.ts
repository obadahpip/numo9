import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import { ORG, SUPPLIER, TEMPLATE, mockRecurringBills } from "./recurring-bills-fixtures";

/**
 * E-03-T08 — the recurring bill template editor on the recurring invoice editor's shared parts:
 * a monthly rent (name, supplier, a supplier invoice number pattern, a line on the bill editor's
 * grid, the same schedule panel, the mode, Save); the preview shows the next bill's supplier
 * invoice number. Server side: backend/tests/test_recurring_bills_api.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("a monthly rent bill with a unique supplier invoice number", async ({ page }) => {
  const state = await mockRecurringBills(page);
  await page.goto(`/o/${ORG}/purchases/recurring-bills/new`);
  const form = page.getByRole("form", { name: "New recurring bill" });
  await expect(form.getByRole("option", { name: "Cedar Supply Co." })).toBeAttached();
  await form.getByRole("textbox", { name: /^Name/ }).fill("Office rent");
  await form.getByRole("combobox", { name: "Supplier" }).selectOption(SUPPLIER);
  await form
    .getByRole("textbox", { name: /^Supplier invoice number/ })
    .fill("RENT-{{month}}-{{year}}");
  await page.getByRole("textbox", { name: "Description, line 1" }).fill("Rent {{month}}");
  await page.getByRole("textbox", { name: "Unit cost, line 1" }).fill("2500");
  await expect(page.locator("[data-schedule-panel] [data-date]")).toHaveCount(6);
  await page.getByRole("radio", { name: /^Approve\b/ }).check();
  await expectAccessible(page);
  await form.getByRole("button", { name: "Save" }).click();
  await expect(page).toHaveURL(new RegExp(`/purchases/recurring-bills/${TEMPLATE}$`));
  expect(state.posts[0]).toMatchObject({
    path: "POST ",
    body: { name: "Office rent", supplier_invoice_no: "RENT-{{month}}-{{year}}", mode: "approve" },
  });
  await expect(page.locator("[data-preview-invoice-no]")).toHaveText("RENT-July-2026");
});

test("a saved template pauses and resumes", async ({ page }) => {
  await mockRecurringBills(page);
  await page.goto(`/o/${ORG}/purchases/recurring-bills/${TEMPLATE}`);
  await expect(page.getByRole("heading", { name: "Recurring bill Office rent" })).toBeVisible();
  await page.getByRole("button", { name: "Pause" }).click();
  await expect(page.getByRole("button", { name: "Resume" })).toBeVisible();
});
