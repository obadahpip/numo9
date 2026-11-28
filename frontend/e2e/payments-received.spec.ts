import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import {
  BANK,
  CUSTOMER,
  OPEN,
  ORG,
  PAYMENT,
  mockPaymentReference,
  payment,
} from "./payments-fixtures";

/**
 * D-05-T09 — Receive payment: a payment over three invoices in under 45 seconds — choose the
 * customer, type the amount (the table auto-allocates oldest due first), record. An overpayment is
 * explained in plain language. Server side: backend/tests/test_payments_received_api.py; the same
 * behaviour runs in Vitest (src/sales/payments/ReceivePaymentScreen.test.tsx).
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("a three-invoice payment is recorded in under 45 seconds", async ({ page }) => {
  await mockCsrf(page);
  await mockPaymentReference(page);
  const posted: unknown[] = [];
  await page.route(`**/api/v1/o/${ORG}/payments-received`, (r) => {
    posted.push(r.request().postDataJSON());
    return r.fulfill({ status: 201, json: payment() });
  });
  await page.route(`**/api/v1/o/${ORG}/payments-received/${PAYMENT}`, (r) =>
    r.fulfill({ json: payment() }),
  );
  const started = Date.now();
  await page.goto(`/o/${ORG}/sales/payments/new`);
  await page.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  await page.getByRole("textbox", { name: "Amount received" }).fill("652");
  await expect(page.getByRole("textbox", { name: "Payment for INV-0103" })).toHaveValue("339.00");
  await expect(page.locator("[data-unallocated]")).toContainText("$0.00");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Record payment" }).click();
  await expect(page).toHaveURL(new RegExp(`/sales/payments/${PAYMENT}$`));
  expect(Date.now() - started).toBeLessThan(45_000);
  expect(posted).toEqual([
    expect.objectContaining({
      customer: CUSTOMER,
      bank_account: BANK,
      amount: "652.00",
      allocations: OPEN.map((i) => ({ invoice: i.id, amount: i.amount_due })),
    }),
  ]);
});

test("an overpayment is kept as a credit, said in plain language", async ({ page }) => {
  await mockCsrf(page);
  await mockPaymentReference(page);
  await page.goto(`/o/${ORG}/sales/payments/new`);
  await page.getByRole("combobox", { name: "Customer" }).selectOption(CUSTOMER);
  await page.getByRole("textbox", { name: "Amount received" }).fill("700");
  await expect(page.locator("[data-credit-notice]")).toContainText(
    "Maple Dental paid $48.00 more than the invoices it pays",
  );
});
