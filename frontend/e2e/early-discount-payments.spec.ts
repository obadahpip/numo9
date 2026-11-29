import { expect, test } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";
import { CUSTOMER, OPEN, ORG, mockPaymentReference } from "./payments-fixtures";

/**
 * E-07-T10 — discount badges with their countdown on the payments received screen: an open
 * invoice still in its early-payment window says what the customer saves and how many days are
 * left. (The batch builder's badges and countdown: payment-batch-builder.spec.ts.) Server side:
 * backend/tests/test_payment_received_discount.py, test_discount_api.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("an invoice in its discount window shows the saving and the days left", async ({ page }) => {
  await mockCsrf(page);
  await mockPaymentReference(page);
  const rows = OPEN.map((row, i) =>
    i === 2
      ? {
          ...row,
          discount_available: "6.78",
          discount_until: "2026-06-17",
          discount_days_left: 2,
          discount_pay: "332.22",
        }
      : row,
  );
  await page.route(`**/api/v1/o/${ORG}/payments-received/open-invoices*`, (r) =>
    r.fulfill({
      json: {
        customer: { id: CUSTOMER, name: "Maple Dental" },
        credit_available: "0.00",
        results: rows,
      },
    }),
  );
  await page.goto(`/o/${ORG}/sales/payments/new`);
  await page.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  const row = page.locator(`[data-open-invoice="${OPEN[2]!.id}"]`);
  await expect(row.locator("[data-discount-badge]")).toContainText(
    "Save $6.78 if $332.22 is paid now",
  );
  await expect(row.locator("[data-discount-countdown]")).toHaveText("2 days left");
  await expect(page.locator("[data-discount-badge]")).toHaveCount(1);
});
