import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";
import { entitlements, mockEntitlements, WITHOUT_ACCOUNTING } from "./entitlements-fixtures";

/**
 * D-06-T09 — the credit note editor and its apply panel: an approved credit note of 226.00 (red
 * "Credit note" chip) is applied to two of the customer's invoices in one flow (113.00 and 100.00
 * — one request), and 13.00 is left. gap-14 — with a package without credit notes the credit note
 * page shows the locked panel at its own URL: no redirect, no navigation. Server side:
 * backend/tests/test_credit_notes_api.py (incl. the 402 on every route). The same behaviour runs
 * in Vitest: src/sales/credit-notes/CreditNoteEditor.test.tsx.
 */
const ORG = "acme";
const NOTE = "cdcdcdcd-0000-4000-8000-000000000001";
const CUSTOMER = "c0c0c0c0-0000-4000-8000-000000000001";
const INVOICES = [
  { id: "1a1a1a1a-0000-4000-8000-000000000011", number: "INV-0011", owed: "113.00" },
  { id: "1a1a1a1a-0000-4000-8000-000000000012", number: "INV-0012", owed: "226.00" },
];

function note(over: Record<string, unknown> = {}) {
  return {
    id: NOTE,
    number: "CN-0001",
    status: "approved",
    status_label: "Approved",
    customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
    invoice: null,
    reference: "RMA-12",
    date: "2026-06-15",
    currency: "CAD",
    total: "226.00",
    amount_applied: "0.00",
    amount_refunded: "0.00",
    remaining: "226.00",
    url: `/o/${ORG}/sales/credit-notes/${NOTE}`,
    tax_mode: "no_tax",
    ship_to_country: "",
    ship_to_province: "",
    discount_type: "none",
    discount_value: "0.0000",
    notes: "",
    subtotal: "226.00",
    discount_total: "0.00",
    tax_total: "0.00",
    version: 2,
    journal: null,
    approved_at: "2026-06-15T15:00:00Z",
    approved_by: "Dana Lee",
    pdf: `/api/v1/o/${ORG}/credit-notes/${NOTE}/pdf`,
    lines: [
      {
        id: "cnl1",
        position: 0,
        item: null,
        description: "Returned chairs",
        quantity: "1.0000",
        unit_price: "226.0000",
        discount_type: "none",
        discount_value: "0.0000",
        account: null,
        tax_code: null,
        tax_overridden: false,
        tracking: {},
        net: "226.00",
        tax_amount: "0.00",
        amount: "226.00",
      },
    ],
    applications: [],
    refunds: [],
    ...over,
  };
}

test.use({ viewport: { width: 1440, height: 900 } });

test("an approved credit note is applied to two invoices in one flow", async ({ page }) => {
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
        results: [{ id: CUSTOMER, display_name: "Maple Leaf Supply Ltd.", roles: ["customer"] }],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax/codes*`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`**/api/v1/o/${ORG}/bank-accounts*`, (r) =>
    r.fulfill({ json: { results: [] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/credit-notes/${NOTE}**`, async (r) => {
    const path = new URL(r.request().url()).pathname;
    if (path.endsWith("/invoices"))
      return r.fulfill({
        json: {
          remaining: "226.00",
          usable: true,
          results: INVOICES.map((invoice) => ({
            id: invoice.id,
            number: invoice.number,
            reference: "",
            date: "2026-06-01",
            due_date: "2026-07-01",
            total: invoice.owed,
            amount_due: invoice.owed,
            url: `/o/${ORG}/sales/invoices/${invoice.id}`,
          })),
        },
      });
    if (path.endsWith("/preview")) return r.fulfill({ status: 404, json: {} });
    if (path.endsWith("/apply")) {
      applied.push(r.request().postDataJSON());
      return r.fulfill({
        json: note({
          status: "partially_applied",
          amount_applied: "213.00",
          remaining: "13.00",
          version: 3,
          applications: INVOICES.map((invoice, i) => ({
            id: `a${i}`,
            date: "2026-06-15",
            amount: i === 0 ? "113.00" : "100.00",
            invoice: { id: invoice.id, number: invoice.number },
            removed: false,
            url: `/o/${ORG}/sales/invoices/${invoice.id}`,
          })),
        }),
      });
    }
    return r.fulfill({ json: note() });
  });
  await page.goto(`/o/${ORG}/sales/credit-notes/${NOTE}`);
  await expect(page.locator("[data-credit-note-chip]")).toHaveText("Credit note");
  const panel = page.getByRole("region", { name: "Apply to invoices" });
  await panel.getByRole("textbox", { name: "Amount to apply to INV-0011" }).fill("113");
  await panel.getByRole("textbox", { name: "Amount to apply to INV-0012" }).fill("100");
  await expect(panel.locator("[data-apply-total]")).toContainText("213.00");
  await expectAccessible(page);
  await panel.getByRole("button", { name: "Apply" }).click();
  await expect(page.getByText("Applied to 2 invoices.")).toBeVisible();
  await expect(panel.locator("[data-remaining]")).toContainText("13.00");
  expect(applied).toEqual([
    {
      applications: [
        { invoice: INVOICES[0]!.id, amount: "113.00" },
        { invoice: INVOICES[1]!.id, amount: "100.00" },
      ],
    },
  ]);
});

test("@gap-14 the credit note page never redirects: the locked panel shows in place", async ({
  page,
}) => {
  await mockCsrf(page);
  await mockEntitlements(page, ORG, entitlements(WITHOUT_ACCOUNTING));
  const navigations: string[] = [];
  page.on("framenavigated", (frame) => {
    if (frame === page.mainFrame()) navigations.push(new URL(frame.url()).pathname);
  });
  for (const path of [`/o/${ORG}/sales/credit-notes/${NOTE}`, `/o/${ORG}/sales/credit-notes/new`]) {
    navigations.length = 0;
    const response = await page.goto(path);
    expect(response?.status()).toBe(200);
    expect(response?.request().redirectedFrom()).toBeNull();
    await expect(page.locator('[data-explain="gated"]')).toBeVisible();
    await page.waitForTimeout(300); // a client-side redirect would land here
    expect(new URL(page.url()).pathname).toBe(path);
    expect(navigations.every((p) => p === path)).toBe(true);
  }
});

test("D-06-T10 the Credit notes tab's count is the number of credit notes it lists", async ({
  page,
}) => {
  await mockCsrf(page);
  const rows = [note(), note({ id: "cdcdcdcd-0000-4000-8000-000000000002", number: "CN-0002" })];
  // D-09-T05: one endpoint answers every tab — its count and, on Credit notes, the notes.
  await page.route(`**/api/v1/o/${ORG}/invoices?*`, (r) => {
    const tab = new URL(r.request().url()).searchParams.get("tab") ?? "all";
    const results = tab === "credit_notes" ? rows.map((n) => ({ kind: "credit_note", ...n })) : [];
    return r.fulfill({
      json: {
        count: results.length,
        page: 1,
        pages: 1,
        tab,
        counts: {},
        tabs: [
          { key: "all", label: "All", count: 0, amount: "0.00", gated: false },
          { key: "credit_notes", label: "Credit notes", count: 2, amount: "0.00", gated: false },
        ],
        results,
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/views?*`, (r) => r.fulfill({ json: [] }));
  await page.goto(`/o/${ORG}/sales/invoices`);
  const tab = page.getByRole("tab", { name: "Credit notes (2)" });
  await expect(tab).toBeVisible();
  await tab.click();
  const table = page.getByRole("table", { name: "Credit notes" });
  await expect(table.locator("[data-credit-note-row]")).toHaveCount(2);
  await expectAccessible(page);
});
