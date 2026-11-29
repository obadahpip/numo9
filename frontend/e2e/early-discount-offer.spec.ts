import { expect, test } from "@playwright/test";

import { BILL, mockBillEditor, savedBill } from "./bills-fixtures";
import { INVOICE, ORG, mockInvoiceEditor, savedInvoice } from "./invoices-fixtures";

/**
 * E-07-T09 — "Pay … by … to save …" on a bill and an invoice that still offer an early-payment
 * discount (the API's discount_* fields), with the days-left chip; the invoice PDF's line:
 * backend/tests/test_invoice_pdf_discount.py.
 */
const OFFER = {
  discount_available: "22.60",
  discount_until: "2026-06-25",
  discount_days_left: 2,
  discount_pay: "1107.40",
};

test.use({ viewport: { width: 1440, height: 900 } });

test("a bill on 2/10 net 30 says what to pay by when to save", async ({ page }) => {
  await mockBillEditor(page);
  const bill = savedBill({
    number: "BILL-0007",
    status: "awaiting_payment",
    status_label: "Awaiting payment",
    total: "1130.00",
    amount_due: "1130.00",
    ...OFFER,
  });
  await page.route(`**/api/v1/o/${ORG}/bills/${BILL}`, (r) => r.fulfill({ json: bill }));
  await page.goto(`/o/${ORG}/purchases/bills/${BILL}`);
  const note = page.locator("[data-early-discount]");
  await expect(note).toContainText("Pay $1,107.40 by");
  await expect(note).toContainText("to save $22.60.");
  await expect(note.locator("[data-discount-countdown]")).toHaveText("2 days left");
});

test("an invoice on 2/10 net 30 shows the customer's discount", async ({ page }) => {
  await mockInvoiceEditor(
    page,
    savedInvoice({
      number: "INV-0042",
      status: "approved",
      status_label: "Approved",
      ...OFFER,
      discount_days_left: 0,
    }),
  );
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  const note = page.locator("[data-early-discount]");
  await expect(note).toContainText("The customer pays $1,107.40 by");
  await expect(note.locator("[data-discount-countdown]")).toHaveText("Last day");
});
