import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { ORG, invoice, mockInvoiceList } from "./sales-list-fixtures";

/**
 * D-09-T08/T09 — the invoices list: tabs incl. Overdue and Credit notes with their counts, the
 * Revised badge, Show voided; keyboard range selection (X, J, Shift+X) and a bulk Send that
 * reports a result per row; accessible (axe) with the bulk bar open. API side:
 * backend/tests/test_sales_overview_api.py and test_sales_bulk.py.
 */
const ROWS = [
  invoice(1, { overdue: false }),
  invoice(2, { number_display: "INV-0002-1", revision: 1, revised: true, overdue: false }),
  invoice(3),
  invoice(4),
  invoice(5),
];

test("tabs, Revised badge and Show voided (T08)", async ({ page }) => {
  await mockCsrf(page);
  const list = await mockInvoiceList(page, () => ROWS);
  await page.goto(`/o/${ORG}/sales/invoices`);
  for (const name of ["All (9)", "Overdue (3)", "Credit notes (2)", "Void (1)"])
    await expect(page.getByRole("tab", { name })).toBeVisible();
  await expect(page.locator("[data-invoice-row]").nth(1)).toContainText("INV-0002-1Revised");
  await page.getByRole("checkbox", { name: "Show voided" }).click();
  await expect.poll(() => list.requests.some((p) => p.get("show_voided") === "1")).toBe(true);
  await page.getByRole("tab", { name: "Overdue (3)" }).click();
  await expect(page).toHaveURL(`/o/${ORG}/sales/invoices?tab=overdue`);
  await expect.poll(() => list.requests.at(-1)?.get("tab")).toBe("overdue");
});

test("keyboard range-select and bulk send with a result per row (T09)", async ({ page }) => {
  await mockCsrf(page);
  await mockInvoiceList(page, () => ROWS);
  let chosen: string[] = [];
  let polls = 0;
  await page.route(`**/api/v1/o/${ORG}/invoices/bulk`, async (route) => {
    chosen = (route.request().postDataJSON() as { invoices: string[] }).invoices;
    await route.fulfill({ status: 202, json: bulkJob("queued", chosen) });
  });
  await page.route(`**/api/v1/o/${ORG}/invoices/bulk/j1`, (route) => {
    polls += 1;
    return route.fulfill({ json: bulkJob(polls > 1 ? "completed" : "running", chosen) });
  });
  await page.goto(`/o/${ORG}/sales/invoices`);
  const grid = page.getByRole("grid", { name: "Invoices" });
  await expect(grid.getByRole("link", { name: "INV-0001" })).toBeVisible();
  await grid.locator("tr[data-row-index='0']").focus();
  await page.keyboard.press("x");
  await page.keyboard.press("j");
  await page.keyboard.press("j");
  await expect(grid.locator("tr[data-row-index='2']")).toBeFocused();
  await page.keyboard.press("Shift+X");
  await expect(page.getByText("3 selected")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Send 3 selected invoices" }).click();
  const panel = page.getByRole("region", { name: "Bulk action" });
  await expect(panel).toContainText("Send finished: 2 done, 1 skipped, 0 failed.");
  await expect(panel).toContainText("INV-0001: Nobody at this customer receives emails");
  expect(chosen).toEqual(ROWS.slice(0, 3).map((r) => r.id));
});

function bulkJob(status: "queued" | "running" | "completed", ids: string[]) {
  const done = status === "completed";
  return {
    id: "j1",
    action: "send",
    action_label: "Send",
    status,
    total: ids.length,
    counts: {
      pending: done ? 0 : ids.length,
      succeeded: done ? ids.length - 1 : 0,
      skipped: done ? 1 : 0,
      failed: 0,
      cancelled: 0,
    },
    created_at: "2026-09-30T12:00:00Z",
    finished_at: done ? "2026-09-30T12:00:05Z" : null,
    file: null,
    results: `/api/v1/o/${ORG}/invoices/bulk/j1/results`,
    rows: ids.map((id, position) => ({
      position,
      label: `INV-000${position + 1}`,
      invoice: { id, url: "/x" },
      customer: null,
      outcome: done ? (position === 0 ? "skipped" : "succeeded") : "pending",
      reason: done && position === 0 ? "no_recipient" : "",
      message:
        done && position === 0 ? "Nobody at this customer receives emails: add an address." : "",
    })),
  };
}
