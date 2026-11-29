import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { INVOICE, ORG, mockRevisions, posted } from "./invoice-revisions-fixtures";

/**
 * D-03b — revising a posted invoice through the UI (§3.4 flow 2): open 101 → Edit → the notice
 * → change a line → reason (required, chips) → Save revision. Server side:
 * backend/tests/test_invoice_revisions_api.py and test_invoice_revision_golden.py.
 */
test.use({ viewport: { width: 1440, height: 900 } });

test("Edit opens revision mode; no reason, no save (T18)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page
    .getByRole("toolbar", { name: "Invoice actions" })
    .getByRole("button", {
      name: "Edit",
      exact: true,
    })
    .click();
  const mode = page.getByRole("region", { name: "Revising invoice 101" });
  await expect(mode).toContainText(
    "Editing a posted invoice creates revision 101-1. The original stays in history.",
  );
  await expectAccessible(page);

  await page.getByRole("button", { name: "Save revision" }).click();
  const reason = mode.getByRole("textbox", { name: "Reason for the revision" });
  await expect(reason).toBeFocused();
  await expect(reason).toHaveAttribute("aria-invalid", "true");
  await expect(mode).toContainText("Say why the invoice is revised.");
  expect(state.saves).toEqual([]);
  expect(state.previews).toBe(0);

  await mode.getByRole("button", { name: "Quantity" }).click();
  await expect(reason).toHaveValue("Quantity");
});

test("the confirmation shows the server's deltas, then saves 101-1 (T19)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const price = page.getByRole("textbox", { name: "Unit price, line 1" });
  await price.fill("226");
  await page.getByRole("button", { name: "Price correction" }).click();
  await page.getByRole("button", { name: "Save revision" }).click();

  const dialog = page.getByRole("dialog", { name: "Save revision 101-1?" });
  await expect(dialog.getByRole("list", { name: "Ledger changes" })).toHaveAttribute(
    "data-revision-deltas",
    "AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046",
  );
  await expect(dialog.getByRole("button", { name: "Back to editing" })).toBeFocused();
  await expectAccessible(page);
  expect(state.saves).toEqual([]);

  await dialog.getByRole("button", { name: "Save revision 101-1" }).click();
  await expect(
    page.getByText("Revision 101-1 saved. The previous version stays in history."),
  ).toBeVisible();
  expect(state.saves).toHaveLength(1);
  expect(state.saves[0]!.ifMatch).toBe('"v4"');
  expect(state.saves[0]!.body).toMatchObject({ reason: "Price correction" });
});

test("selector, history and the Revised badge (T20)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("button", { name: "Tax" }).click();
  await page.getByRole("button", { name: "Save revision" }).click();
  await page.getByRole("button", { name: "Save revision 101-1" }).click();

  await expect(page.getByRole("heading", { name: "Invoice 101-1" })).toBeVisible();
  await expect(page.locator("[data-revised]")).toHaveText("Revised");
  const selector = page.getByRole("radiogroup", { name: "Revisions" });
  await expect(selector).toHaveAttribute("data-revision-selector", "101 · 101-1");
  const history = page.getByRole("region", { name: "History" });
  await expect(history.getByRole("listitem")).toHaveCount(2);
  await expectAccessible(page);

  await selector.getByRole("radio", { name: "101-1 (current)" }).press("ArrowLeft");
  await expect(page.getByRole("heading", { name: "Invoice 101" })).toBeVisible();
  await expect(page).toHaveURL(/\?revision=0$/);
  await expect(page.getByRole("note")).toContainText("superseded on");
  await page.getByRole("button", { name: "Open the current version (101-1)" }).click();
  await expect(page.getByRole("heading", { name: "Invoice 101-1" })).toBeVisible();
  expect(state.saves).toHaveLength(1);
});

test("list rows carry the Revised badge (T20)", async ({ page }) => {
  await mockRevisions(page);
  await page.route(`**/api/v1/o/${ORG}/invoices?*`, (r) =>
    r.fulfill({
      json: {
        count: 2,
        page: 1,
        pages: 1,
        tab: "all",
        tabs: [],
        counts: {},
        results: [
          { kind: "invoice", ...posted({ number_display: "101-1", revision: 1 }) },
          { kind: "invoice", ...posted({ id: "i2", number: "102", number_display: "102" }) },
        ],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/views?*`, (r) => r.fulfill({ json: [] }));
  await page.goto(`/o/${ORG}/sales/invoices`);
  const rows = page.locator("[data-invoice-row]");
  await expect(rows.nth(0)).toContainText("101-1Revised");
  await expect(rows.nth(1).locator("[data-revised]")).toHaveCount(0);
  await expectAccessible(page);
});

test("the diff of 101 vs 101-1 highlights the changed line, accessibly (T21)", async ({ page }) => {
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("button", { name: "Quantity" }).click();
  await page.getByRole("button", { name: "Save revision" }).click();
  await page.getByRole("button", { name: "Save revision 101-1" }).click();
  expect(state.saves).toHaveLength(1);

  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}?revision=0`);
  const diff = page.getByRole("region", { name: "What changed from 101 to 101-1" });
  await expect(diff.locator('[data-line-change="changed"] [data-changed="amount"]')).toBeVisible();
  await expect(diff).toContainText("Total −113.00 · tax −13.00");
  await expectAccessible(page);

  await page.getByRole("button", { name: "Open the current version (101-1)" }).click();
  await page.getByRole("button", { name: "Compare 101 with 101-1" }).click();
  const dialog = page.getByRole("dialog", { name: "Compare 101 with 101-1" });
  await expect(dialog.locator("[data-diff-lines]")).toBeVisible();
  await expectAccessible(page);
});

test("a second editor gets the conflict dialog and keeps their input (T22, two contexts)", async ({
  browser,
}) => {
  const first = await (await browser.newContext()).newPage();
  const second = await (await browser.newContext()).newPage();
  const state = await mockRevisions(first);
  await mockRevisions(second, posted(), state);
  for (const page of [first, second]) {
    await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
    await page.getByRole("button", { name: "Edit", exact: true }).click();
  }

  await first.getByRole("button", { name: "Price correction" }).click();
  await first.getByRole("button", { name: "Save revision" }).click();
  await first.getByRole("button", { name: "Save revision 101-1" }).click();
  await expect(first.getByText(/Revision 101-1 saved/)).toBeVisible();

  await second.getByRole("textbox", { name: "Reference" }).fill("PO-900");
  await second.getByRole("button", { name: "Other" }).click();
  await second.getByRole("textbox", { name: "Reason for the revision" }).fill("New PO number");
  await second.getByRole("button", { name: "Save revision" }).click();
  const dialog = second.getByRole("dialog", { name: "Someone else saved this invoice" });
  await expect(dialog).toContainText("saved revision 101-1");
  const mine = dialog.getByRole("textbox", { name: "Your changes (not saved)" });
  await expect(mine).toHaveValue(/Reason: New PO number/);
  await expect(mine).toHaveValue(/Reference: PO-900/);
  await expect(dialog.getByRole("button", { name: "Copy my changes" })).toBeFocused();
  await expectAccessible(second);

  await dialog.getByRole("button", { name: "Reload" }).click();
  await expect(second.getByRole("heading", { level: 1, name: "Invoice 101-1" })).toBeVisible();
  await expect(second.getByRole("textbox", { name: "Reason for the revision" })).toHaveValue(
    "New PO number",
  );
  expect(state.saves).toHaveLength(1); // the stale save wrote nothing
});

test("an old invoice link lands on the current revision with the notice (T23)", async ({
  page,
}) => {
  const token = "eyJvIjoiYWNtZSJ9:sig";
  await mockCsrf(page);
  await page.route(`**/api/v1/invoice-view/${token}/current`, (r) =>
    r.fulfill({
      json: {
        organisation: "Refined Books Inc.",
        customer: "Acme",
        number: "101-1",
        sent_number: "101",
        revised: true,
        revised_on: "2026-11-02",
        revision: 1,
        date: "2026-10-26",
        due_date: "2026-11-25",
        currency: "CAD",
        total: "1017.00",
        amount_due: "1017.00",
        pdf: `/api/v1/invoice-view/${token}/pdf`,
      },
    }),
  );
  // The email's link redirects here once the invoice is revised (backend:
  // test_invoice_revision_public_link.py).
  await page.goto(`/i/${token}`);
  await expect(page.getByRole("status")).toContainText("This invoice was revised");
  await expect(page.getByRole("heading", { level: 1, name: "Invoice 101-1" })).toBeVisible();
  await expect(page.getByRole("link", { name: "View invoice 101-1 (PDF)" })).toHaveAttribute(
    "href",
    `/api/v1/invoice-view/${token}/pdf`,
  );
  await expectAccessible(page);
});

test("golden scenario: 101 at 1,130.00 → 101-1 at 1,017.00 through the UI (T24)", async ({
  page,
}) => {
  // The same figures as backend/tests/test_invoice_revision_golden.py (numo9.sales.golden).
  const state = await mockRevisions(page);
  await page.goto(`/o/${ORG}/sales/invoices/${INVOICE}`);
  await expect(page.getByRole("heading", { name: "Invoice 101" })).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByRole("button", { name: "Quantity" }).click();
  await page
    .getByRole("textbox", { name: "Reason for the revision" })
    .fill("Price correction: 9 hours, not 10");
  await page.getByRole("button", { name: "Save revision" }).click();
  const confirm = page.getByRole("dialog", { name: "Save revision 101-1?" });
  await expect(confirm.getByRole("list", { name: "Ledger changes" })).toHaveAttribute(
    "data-revision-deltas",
    "AR for Acme −113.00 · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046",
  );
  await expect(confirm).toContainText("Invoice total 1,130.00 → 1,017.00 (−113.00).");
  await confirm.getByRole("button", { name: "Save revision 101-1" }).click();

  await expect(page.getByRole("heading", { name: "Invoice 101-1" })).toBeVisible();
  await expect(page.locator("[data-revised]")).toHaveText("Revised");
  await expect(page.getByRole("radiogroup", { name: "Revisions" })).toHaveAttribute(
    "data-revision-selector",
    "101 · 101-1",
  );
  await page.getByRole("radio", { name: "101", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Invoice 101" })).toBeVisible();
  await expect(page.getByText("Superseded").first()).toBeVisible();
  await expect(page.getByRole("region", { name: "What changed from 101 to 101-1" })).toContainText(
    "Total −113.00 · tax −13.00",
  );
  expect(state.saves).toHaveLength(1);
  expect(state.saves[0]!.body).toMatchObject({ reason: "Price correction: 9 hours, not 10" });
});
