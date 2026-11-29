import { expect, test } from "@playwright/test";

import { expectAccessible, jsonBody, mockCsrf } from "./auth-helpers";
import { BATCH, ORG, batch, candidates, mockBankAccounts } from "./payment-batches-fixtures";

/**
 * E-06-T12 — the batch builder: a batch of 20 bills is built in well under 2 minutes — filter
 * chips narrow the list, "Select all shown" takes every bill, discount badges show the open
 * early-payment discounts (taken by default), the totals bar adds up, one request creates the
 * batch. Server side: backend/tests/test_payment_batches_api.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("a batch of 20 bills in under 2 minutes", async ({ page }) => {
  const started = Date.now();
  await mockCsrf(page);
  await mockBankAccounts(page);
  const bills = candidates(20);
  const created: Record<string, unknown>[] = [];
  await page.route(`**/api/v1/o/${ORG}/payment-batches/candidates?*`, (r) =>
    r.fulfill({ json: { method: "cheque", today: "2026-06-20", results: bills } }),
  );
  await page.route(`**/api/v1/o/${ORG}/payment-batches`, (r) => {
    created.push(jsonBody(r));
    return r.fulfill({ status: 201, json: batch({ method: "cheque" }) });
  });
  await page.route(`**/api/v1/o/${ORG}/payment-batches/${BATCH}`, (r) =>
    r.fulfill({ json: batch({ method: "cheque" }) }),
  );
  await page.goto(`/o/${ORG}/purchases/payment-batches/new`);
  const rows = page.locator("[data-candidates] tbody tr");
  await expect(rows).toHaveCount(20);
  await expect(page.locator("[data-discount-badge]")).toHaveCount(4);
  // E-07-T10: each discount badge has its countdown.
  await expect(page.locator("[data-discount-countdown]").first()).toHaveText("2 days left");
  await page.getByRole("button", { name: "Discount ends soon" }).click();
  await expect(rows).toHaveCount(4);
  await page.getByRole("button", { name: "Discount ends soon" }).click();
  await page.getByRole("button", { name: "Overdue" }).click();
  await expect(rows).toHaveCount(4); // due 18 and 19 June (bills 1, 2, 13 and 14)
  await page.getByRole("button", { name: "Overdue" }).click();
  await page.getByRole("checkbox", { name: "Select all shown" }).click();
  const bar = page.getByRole("region", { name: "Batch totals" });
  await expect(bar.locator("[data-totals-count]")).toHaveText("20 bills · 2 suppliers");
  // Σ owed = 20 × 100 + 10 × (0…19) = 3,900.00; discounts 2 % of 100, 150, 200, 250 = 14.00.
  await expect(bar.locator("[data-totals-discount]")).toContainText("14.00");
  await expect(bar.locator("[data-totals-amount]")).toContainText("3,886.00");
  await expectAccessible(page);
  await page.getByRole("button", { name: "Create batch" }).click();
  await expect(page).toHaveURL(new RegExp(`/purchases/payment-batches/${BATCH}$`));
  expect(created).toHaveLength(1);
  const sent = created[0] as { payments: { bill: string; amount: string }[] };
  expect(sent.payments).toHaveLength(20);
  // The discount is worked out by the server at the payment date (E-07-T04).
  expect(sent.payments[0]).toEqual({ bill: bills[0]!.id, amount: "98.00" });
  expect(Date.now() - started).toBeLessThan(120_000);
});
