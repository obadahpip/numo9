import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * F-05-T14 — the reconciliation report screen and its exports. "Export equals the screen": the
 * export endpoint renders the screen's rows (same order, labels and amounts) through the K-01
 * report exports; that equality is asserted on the real API in
 * backend/tests/test_reconciliation_report_export.py, and the screen's rows in
 * src/banking/reconcile/ReconciliationReport.test.tsx (Vitest). Here: the screen, and that the
 * PDF / Excel downloads ask for the date on screen.
 */
const ORG = "acme";
const ID = "6ca1b880-64f7-4053-80e3-0c3618895553";
const BASE = `**/api/v1/o/${ORG}/bank-accounts/${ID}`;

const REPORT = {
  bank_account: { id: ID, name: "Business Chequing" },
  as_of: "2026-05-31",
  enabled: true,
  opening_balance: "9880.00",
  opening_date: "2026-01-01",
  statement_balance: "18402.11",
  statement_balance_source: "statement",
  reconciled_balance: "18402.11",
  difference: "0.00",
  ledger_balance: "17461.74",
  progress: { reconciled: 52, total: 52 },
  unreconciled_lines: { count: 0, total: "0.00", results: [] },
  unpresented: {
    count: 1,
    total: "-1640.37",
    results: [
      {
        ref: "j1:2",
        journal: { id: "j1", number: "JE-001042" },
        line: 2,
        date: "2026-05-29",
        amount: "-1640.37",
        kind: "spend",
        source: { type: "banking.banktransaction", id: "t1" },
        contact: "Harbour Movers",
        description: "Cheque 1042",
      },
    ],
  },
};

test("the report and its PDF / Excel exports for the date on screen", async ({ page }) => {
  const exports: string[] = [];
  await mockCsrf(page);
  await page.route(`${BASE}/reconcile/report?*`, (r) => r.fulfill({ json: REPORT }));
  await page.route(`${BASE}/reconcile/report`, (r) => r.fulfill({ json: REPORT }));
  await page.route(`${BASE}/reconcile/report/export*`, async (r) => {
    exports.push(r.request().url());
    await r.fulfill({
      body: "x",
      headers: {
        "Content-Type": "application/pdf",
        "Content-Disposition": 'attachment; filename="bank-reconciliation.pdf"',
      },
    });
  });
  await page.goto(`/o/${ORG}/banking/${ID}/reconcile/report`);
  await expect(
    page.getByRole("heading", { name: "Bank reconciliation — Business Chequing" }),
  ).toBeVisible();
  await expect(page.getByText("Difference $0.00")).toBeVisible();
  await expect(page.getByRole("table", { name: "Unpresented ledger items" })).toContainText(
    "Harbour Movers · Cheque 1042",
  );
  await expectAccessible(page);

  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "PDF" }).click();
  await download;
  expect(exports.at(-1)).toContain("/reconcile/report/export?file=pdf&as_of=2026-05-31");
  const sheet = page.waitForEvent("download");
  await page.getByRole("link", { name: "Excel (.xlsx)" }).click();
  await sheet;
  expect(exports.at(-1)).toContain("/reconcile/report/export?file=xlsx&as_of=2026-05-31");
});
