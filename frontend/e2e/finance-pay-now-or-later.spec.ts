import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import { BILL, mockBillEditor, savedBill } from "./bills-fixtures";
import { INVOICE, ORG, mockInvoiceEditor, savedInvoice } from "./invoices-fixtures";

/**
 * FN-04-T14 — F5 flow: an approved bill on 2/10 net 30 shows "Pay now or later?" with both
 * choices, the cost of waiting (37.24 % a year, Numo9 default formula) and the actions to the
 * batch builder (today, or dated on the due date); an overdue invoice shows its accrued interest
 * chip. APIs mocked.
 */
const COST = {
  bill: { id: BILL },
  state: "open",
  currency: "CAD",
  discount_pct: "2",
  discount_days: 10,
  net_days: 30,
  bill_date: "2026-06-15",
  discount_until: "2026-06-25",
  due_date: "2026-07-15",
  amount_due: "1130.00",
  discount: "22.60",
  pay_now: "1107.40",
  pay_later: "1130.00",
  extra_days: 20,
  days_left: 2,
  captured_on: null,
  annual_cost: "0.3724489795918367",
  annual_cost_pct: "37.24",
  formula: {
    key: "finance.cost_of_forgoing_discount",
    version: 1,
    scope: "platform",
    is_default: true,
    expression: "(d/(1-d))*(365/(N-D))",
    inputs: { d: "0.02", N: "30", D: "10" },
  },
};

test.use({ viewport: { width: 1440, height: 900 } });

test("F5: pay now or later on a discountable bill", async ({ page }) => {
  await mockBillEditor(page);
  const bill = savedBill({
    number: "BILL-0107",
    status: "awaiting_payment",
    status_label: "Awaiting payment",
    total: "1130.00",
    amount_due: "1130.00",
  });
  await page.route(`**/api/v1/o/${ORG}/bills/${BILL}`, (r) => r.fulfill({ json: bill }));
  await page.route(`**/api/v1/o/${ORG}/finance/bills/${BILL}/cost-of-forgoing`, (r) =>
    r.fulfill({ json: COST }),
  );
  await page.goto(`/o/${ORG}/purchases/bills/${BILL}`);
  const panel = page.getByRole("region", { name: "Pay now or later?" });
  await expect(panel).toContainText("2 % off if paid within 10 days, otherwise due in 30 days.");
  await expect(panel.locator("[data-choice=discount]")).toContainText(
    "Pay $1,107.40 · save $22.60 (2 %)",
  );
  await expect(panel.locator("[data-choice=due]")).toContainText("20 more days of credit");
  await expect(panel.locator("[data-cost-of-waiting]")).toContainText(
    "Cost of waiting: 37.24 % a year",
  );
  await expect(panel.getByRole("link", { name: "Pay $1,107.40 now" })).toHaveAttribute(
    "href",
    `/o/${ORG}/purchases/payment-batches/new?q=BILL-0107`,
  );
  await expect(panel.getByRole("link", { name: /Schedule for/ })).toHaveAttribute(
    "href",
    `/o/${ORG}/purchases/payment-batches/new?date=2026-07-15&q=BILL-0107`,
  );
  await expect(page.locator("[data-early-discount]")).toHaveCount(0);
  await expectAccessible(page);
});

test("an overdue invoice shows the interest accrued", async ({ page }) => {
  await mockInvoiceEditor(
    page,
    savedInvoice({
      number: "INV-0042",
      status: "approved",
      status_label: "Approved",
      due_date: "2026-10-16",
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/finance/invoices/${INVOICE}/interest-accrued`, (r) =>
    r.fulfill({
      json: {
        invoice: { id: INVOICE },
        as_at: "2026-11-30",
        overdue: true,
        accrued: "22.19",
        currency: "CAD",
        skipped: null,
        calculation: { start: "2026-10-16", end: "2026-11-30", days: 45, balance: "1000.00" },
        terms: { rate_pct: "1.5", period: "month" },
      },
    }),
  );
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await expect(page.locator("[data-interest-accrued]")).toContainText("Interest accrued: $22.19");
});
