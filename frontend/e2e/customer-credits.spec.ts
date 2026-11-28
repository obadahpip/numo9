import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { CUSTOMER, OPEN, ORG, mockPaymentReference } from "./payments-fixtures";

/**
 * D-05-T11 — customer credits: applying a credit to an invoice reduces the invoice's balance (the
 * apply panel reloads the invoices). Server side: backend/tests/test_payments_received_api.py
 * (test_credits_apply_reduces_balance_and_refund); Vitest:
 * src/sales/payments/CustomerCreditsList.test.tsx.
 */
const CREDIT = "cc0cc0cc-0000-4000-8000-000000000001";

function credit(remaining: string) {
  return {
    id: CREDIT,
    source: "overpayment",
    source_label: "Overpayment",
    customer: { id: CUSTOMER, name: "Maple Dental" },
    date: "2026-06-10",
    amount: "150.00",
    applied: (150 - Number(remaining)).toFixed(2),
    refunded: "0.00",
    remaining,
    currency: "CAD",
    payment: null,
    url: `/o/${ORG}/sales/customer-credits?credit=${CREDIT}`,
    applications: [],
    refunds: [],
  };
}

test.use({ viewport: { width: 1440, height: 900 } });

test("applying a credit reduces the invoice balance", async ({ page }) => {
  await mockCsrf(page);
  await mockPaymentReference(page);
  let left = "150.00";
  const owed: Record<string, string> = Object.fromEntries(OPEN.map((i) => [i.id, i.amount_due]));
  await page.route(`**/api/v1/o/${ORG}/credits?*`, (r) =>
    r.fulfill({
      json: { count: 1, page: 1, pages: 1, total_remaining: left, results: [credit(left)] },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/credits/${CREDIT}/invoices`, (r) =>
    r.fulfill({
      json: {
        remaining: left,
        results: OPEN.map((i) => ({ ...i, amount_due: owed[i.id] })).filter(
          (i) => Number(i.amount_due) > 0,
        ),
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/credits/${CREDIT}/apply`, (r) => {
    const body = r.request().postDataJSON() as {
      applications: { invoice: string; amount: string }[];
    };
    for (const row of body.applications)
      owed[row.invoice] = (Number(owed[row.invoice]) - Number(row.amount)).toFixed(2);
    left = "50.00";
    return r.fulfill({ json: credit(left) });
  });
  await page.goto(`/o/${ORG}/sales/customer-credits`);
  await page.getByRole("button", { name: "Apply to invoices" }).click();
  const panel = page.getByRole("region", { name: "Apply Maple Dental's credit" });
  const second = OPEN[1]!;
  await panel.getByRole("textbox", { name: `Credit to apply to ${second.number}` }).fill("100");
  await expectAccessible(page);
  await panel.getByRole("button", { name: "Apply credit" }).click();
  await expect(panel.getByText("Applied $100.00 to 1 invoice")).toBeVisible();
  await expect(panel.locator(`[data-open-invoice="${second.id}"] [data-owed]`)).toHaveText(
    "$100.00",
  );
  await expect(page.locator(`[data-credit="${CREDIT}"] [data-left]`)).toHaveText("$50.00");
});
