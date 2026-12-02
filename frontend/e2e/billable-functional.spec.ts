import { expect, test } from "@playwright/test";

import {
  INVOICE,
  ORG,
  SECOND,
  entries,
  invoiceWith,
  mockBilling,
  release,
  typedLine,
  type BillingState,
} from "./billable-fixtures";
import { posted, mockRevisions } from "./invoice-revisions-fixtures";
import { mockInvoiceEditor } from "./invoices-fixtures";

/**
 * J-03-T10 — time & expense to invoice end to end in the UI, on a stateful mocked API: submitted
 * time is approved in the time approvals list → pulled into a draft invoice from the picker →
 * the posted invoice is revised (D-03b) removing the cabinets line → the next pull offers the
 * released cabinets time and never the demolition time still billed. The same flow runs on the
 * real API in backend/tests/test_billable_functional.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("time → approve → invoice → revise → next pull excludes billed (T10)", async ({ page }) => {
  const state: BillingState = { entries: entries(), lines: {}, pulls: [] };
  await mockInvoiceEditor(page, invoiceWith(INVOICE, [typedLine()]));
  await mockBilling(page, state);

  // 1. Approve the submitted week.
  await page.goto(`/o/${ORG}/projects/time-approvals`);
  await page.getByRole("checkbox", { name: "Select every entry on the page" }).click();
  await page.getByRole("button", { name: "Approve 2" }).click();
  await expect(page.getByRole("status").filter({ hasText: "2 entries approved." })).toBeVisible();
  expect(state.entries.map((e) => e.status)).toEqual(["approved", "approved"]);

  // 2. Pull both into the draft invoice.
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Add billable items" }).click();
  const drawer = page.getByRole("dialog", { name: /Add billable items/ });
  await drawer.getByRole("checkbox", { name: "Select all (2)" }).click();
  await expect(drawer.getByText(/Running total/)).toHaveText(
    "Running total $1,372.50 (before tax)",
  );
  await drawer.getByRole("button", { name: "Add 2 lines" }).click();
  await expect(page.getByText("2 lines added from billable items.")).toBeVisible();
  expect(state.entries.map((e) => e.status)).toEqual(["billed", "billed"]);

  // 3. The invoice is posted; revise it, removing the cabinets line (line 3).
  const lines = state.lines[INVOICE]!;
  const revisions = await mockRevisions(page, posted({ lines }));
  await mockBilling(page, state); // mockRevisions re-routes every invoice URL: billing first again
  await page.route(`**/api/v1/o/${ORG}/invoices/${INVOICE}/revisions`, async (r) => {
    if (r.request().method() !== "POST") return r.fallback();
    const body = r.request().postDataJSON() as { lines: { billable_key?: string }[] };
    release(state, INVOICE, body.lines); // the server releases what a revision removed
    return r.fallback();
  });
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("button", { name: "Delete line 3" }).click();
  await page.getByRole("button", { name: "Quantity" }).click();
  await page.getByRole("button", { name: "Save revision" }).click();
  await page
    .getByRole("dialog", { name: "Save revision 101-1?" })
    .getByRole("button", { name: "Save revision 101-1" })
    .click();
  await expect(
    page.getByText("Revision 101-1 saved. The previous version stays in history."),
  ).toBeVisible();
  const saved = revisions.saves[0]!.body as { lines: { billable_key?: string }[] };
  expect(saved.lines.map((l) => Boolean(l.billable_key))).toEqual([false, true]);
  expect(state.entries.map((e) => e.status)).toEqual(["billed", "approved"]);

  // 4. The next pull: only the released cabinets time; the billed demolition is excluded.
  await page.route(`**/api/v1/o/${ORG}/invoices/${SECOND}`, (r) =>
    r.fulfill({ json: invoiceWith(SECOND, [typedLine()]) }),
  );
  await page.goto(`/o/${ORG}/sales/invoices/${SECOND}`);
  await page.getByRole("button", { name: "Add billable items" }).click();
  const next = page.getByRole("dialog", { name: /Add billable items/ });
  await expect(next.getByRole("checkbox", { name: "Select all (1)" })).toBeVisible();
  await expect(next.getByText("Jo Tremblay")).toBeVisible();
  await expect(next.getByText("Alex Morin")).toHaveCount(0);
});
