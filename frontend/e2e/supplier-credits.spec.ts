import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { EXPENSE, SUPPLIER } from "./bills-fixtures";

/**
 * E-03-T09 — the supplier credit apply panel: an approved credit of 400.00 is applied to two of the
 * supplier's bills in one flow (300.00 and 50.00 — one request), and 50.00 is left. Server side:
 * backend/tests/test_supplier_credits_api.py, test_supplier_credit_apply.py.
 */
const ORG = "acme";
const CREDIT = "5c5c5c5c-0000-4000-8000-000000000001";
const BILLS = [
  { id: "b3b3b3b3-0000-4000-8000-000000000001", number: "BILL-0011", owed: "300.00" },
  { id: "b3b3b3b3-0000-4000-8000-000000000002", number: "BILL-0012", owed: "200.00" },
];

function credit(over: Record<string, unknown> = {}) {
  return {
    id: CREDIT,
    status: "approved",
    supplier: { id: SUPPLIER, name: "Cedar Supply Co." },
    supplier_reference: "CN-77",
    reference: "",
    date: "2026-06-15",
    total: "400.00",
    amount_applied: "0.00",
    amount_refunded: "0.00",
    remaining: "400.00",
    url: `/o/${ORG}/purchases/supplier-credits/${CREDIT}`,
    bill: null,
    currency: "CAD",
    tax_mode: "no_tax",
    discount_type: "none",
    discount_value: "0.0000",
    notes: "",
    subtotal: "400.00",
    discount_total: "0.00",
    tax_total: "0.00",
    version: 2,
    journal: null,
    approved_at: "2026-06-15T15:00:00Z",
    lines: [
      {
        id: "scl1",
        position: 0,
        description: "Returned tiles",
        quantity: "1.0000",
        unit_price: "400.0000",
        discount_type: "none",
        discount_value: "0.0000",
        account: { id: EXPENSE, code: "6100", name: "Office supplies" },
        tax_code: null,
        tracking: {},
        net: "400.00",
        tax_amount: "0.00",
        amount: "400.00",
      },
    ],
    applications: [],
    refunds: [],
    ...over,
  };
}

test.use({ viewport: { width: 1440, height: 900 } });

test("an approved credit is applied to two bills in one flow", async ({ page }) => {
  await mockCsrf(page);
  const applied: unknown[] = [];
  await page.route(`**/api/v1/o/${ORG}/accounts?*`, (r) =>
    r.fulfill({ json: { count: 0, results: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/contacts?*`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        next_offset: null,
        role_counts: {},
        results: [{ id: SUPPLIER, display_name: "Cedar Supply Co.", roles: ["supplier"] }],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax/codes*`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`**/api/v1/o/${ORG}/bank-accounts*`, (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/supplier-credits/${CREDIT}**`, async (r) => {
    const path = new URL(r.request().url()).pathname;
    if (path.endsWith("/bills"))
      return r.fulfill({
        json: {
          remaining: "400.00",
          results: BILLS.map((b, i) => ({
            id: b.id,
            number: b.number,
            supplier_invoice_no: `CS-100${i + 1}`,
            date: "2026-06-01",
            due_date: "2026-07-01",
            total: b.owed,
            amount_due: b.owed,
            url: `/o/${ORG}/purchases/bills/${b.id}`,
          })),
        },
      });
    if (path.endsWith("/apply")) {
      applied.push(r.request().postDataJSON());
      return r.fulfill({
        json: credit({
          status: "partially_applied",
          amount_applied: "350.00",
          remaining: "50.00",
          version: 3,
          applications: BILLS.map((b, i) => ({
            id: `a${i}`,
            date: "2026-06-15",
            amount: i === 0 ? "300.00" : "50.00",
            bill: { id: b.id, number: b.number },
            url: `/o/${ORG}/purchases/bills/${b.id}`,
          })),
        }),
      });
    }
    return r.fulfill({ json: credit() });
  });
  await page.goto(`/o/${ORG}/purchases/supplier-credits/${CREDIT}`);
  const panel = page.getByRole("region", { name: "Apply to bills" });
  await panel.getByRole("textbox", { name: "Amount to apply to BILL-0011" }).fill("300");
  await panel.getByRole("textbox", { name: "Amount to apply to BILL-0012" }).fill("50");
  await expect(panel.locator("[data-apply-total]")).toContainText("350.00");
  await expectAccessible(page);
  await panel.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText("Applied to 2 bills.")).toBeVisible();
  await expect(panel.locator("[data-remaining]")).toContainText("50.00");
  expect(applied).toEqual([
    {
      applications: [
        { bill: BILLS[0]!.id, amount: "300.00" },
        { bill: BILLS[1]!.id, amount: "50.00" },
      ],
    },
  ]);
});
