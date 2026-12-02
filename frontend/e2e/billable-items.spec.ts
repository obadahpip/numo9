import { expect, test } from "@playwright/test";

import { expectAccessible } from "./auth-helpers";
import {
  INVOICE,
  ORG,
  RENO,
  entries,
  invoiceWith,
  mockBilling,
  typedLine,
  type BillingState,
} from "./billable-fixtures";
import { CUSTOMER, mockInvoiceEditor } from "./invoices-fixtures";

/**
 * J-03-T08 — the billable items picker in the invoice editor: the drawer lists the customer's
 * approved billable time grouped by project and task, select all, and the running total equals
 * the lines added; "Invoice unbilled" on the project page opens a new draft with the picker on
 * the project. Server side: backend/tests/test_billable_api.py and test_billable_pull.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

function approvedState(): BillingState {
  const state: BillingState = { entries: entries(), lines: {}, pulls: [] };
  for (const e of state.entries) e.status = "approved";
  return state;
}

test("picker: the running total equals the lines added (T08)", async ({ page }) => {
  await mockInvoiceEditor(page);
  const state = approvedState();
  await mockBilling(page, state);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await expect(page.getByRole("heading", { name: "Draft invoice" })).toBeVisible();
  await page.getByRole("button", { name: "Add billable items" }).click();
  const drawer = page.getByRole("dialog", { name: "Add billable items — Maple Leaf Supply Ltd." });
  const project = drawer.getByRole("region", { name: "RENO-24 Kitchen renovation" });
  await expect(project.getByText("Demolition")).toBeVisible();
  await expect(project.getByText("Cabinet install")).toBeVisible();
  await drawer.getByRole("checkbox", { name: "Select all (2)" }).click();
  await drawer.getByRole("radio", { name: "One line per task" }).check();
  // 7:30 × 95.00 + 6:00 × 110.00 = 712.50 + 660.00
  await expect(drawer.getByText(/Running total/)).toHaveText(
    "Running total $1,372.50 (before tax)",
  );
  await expectAccessible(page);
  await drawer.getByRole("button", { name: "Add 2 lines" }).click();
  await expect(drawer).toBeHidden();
  await expect(page.getByText("2 lines added from billable items.")).toBeVisible();
  const billed = page.locator("[data-billed-lines]");
  await expect(billed).toContainText("2 lines carry billed time or expenses.");
  // the lines added total exactly the running total
  const added = (state.lines[INVOICE] ?? []).filter((l) => l.billable_key);
  expect(added.reduce((n, l) => n + Number(l.net), 0).toFixed(2)).toBe("1372.50");
  await expect(page.getByRole("textbox", { name: "Description, line 2" })).toHaveValue(
    /RENO-24 · Demolition/,
  );
  const dry = state.pulls.filter((p) => p.dry_run);
  const add = state.pulls.filter((p) => !p.dry_run);
  expect(dry.length).toBeGreaterThan(0);
  expect(add).toHaveLength(1);
  expect(add[0]).toMatchObject({ grouping: "task", markup_pct: "0" });
});

test("project page: Invoice unbilled opens a new draft with the picker (T08)", async ({ page }) => {
  await mockInvoiceEditor(page, invoiceWith(INVOICE, [typedLine()]));
  const state = approvedState();
  await mockBilling(page, state);
  const figures = {
    revenue: "0.00",
    direct_cost: "0.00",
    time_cost: "0.00",
    cost: "0.00",
    margin: "0.00",
    margin_pct: null,
    health: "none",
  };
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO.id}`, (r) =>
    r.fulfill({
      json: {
        ...RENO,
        description: "",
        customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
        status: "active",
        status_label: "Active",
        start_date: null,
        end_date: null,
        budget_revenue: "0.00",
        budget_cost: "0.00",
        target_margin_pct: null,
        url: `/o/${ORG}/projects/${RENO.id}`,
        updated_at: "2026-11-30T10:00:00Z",
        actual: figures,
        tasks: [],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO.id}/pnl*`, (r) =>
    r.fulfill({ status: 404, json: {} }),
  );
  await page.route(`**/api/v1/o/${ORG}/projects/${RENO.id}/unbilled`, (r) =>
    r.fulfill({
      json: {
        project: RENO,
        customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
        currency: "CAD",
        time: { count: 2, minutes: 810, amount: "1372.50" },
        expenses: { count: 0, amounts: [] },
      },
    }),
  );
  await page.goto(`/o/${ORG}/projects/${RENO.id}`);
  const unbilled = page.getByRole("region", { name: "Unbilled work" });
  await expect(unbilled).toContainText("13:30 h · $1,372.50");
  await unbilled.getByRole("link", { name: "Invoice unbilled" }).click();
  await expect(page).toHaveURL(new RegExp(`/sales/invoices/new\\?customer=${CUSTOMER}`));
  const drawer = page.getByRole("dialog", { name: /Add billable items/ });
  await expect(drawer).toBeVisible();
  await expect(drawer.getByRole("combobox", { name: "Project" })).toHaveValue(RENO.id);
});
