import { expect, test, type Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

/**
 * D-09-T07 — the sales overview is the shared OverviewPage (gap-22: the purchases overview's
 * component); a tile opens the invoices list on the tab of the same key with the same count
 * (gap-06; API side: backend/tests/test_sales_overview_api.py); a card answering 500 shows what
 * failed, Try again and the reference, and Try again recovers (gap-05).
 */
const ORG = "acme";
const tiles = [
  { key: "draft", label: "Draft", count: 2, amount: "339.00", href: "" },
  { key: "awaiting_approval", label: "Awaiting approval", count: 1, amount: "565.00", href: "" },
  { key: "awaiting_payment", label: "Awaiting payment", count: 5, amount: "4825.00", href: "" },
  { key: "overdue", label: "Overdue", count: 3, amount: "2678.00", href: "" },
];
const aging = [
  { key: "current", label: "Current", count: 2, amount: "2147.00" },
  { key: "1_30", label: "1–30 days", count: 1, amount: "452.00" },
  { key: "31_60", label: "31–60 days", count: 1, amount: "2000.00" },
  { key: "61_90", label: "61–90 days", count: 0, amount: "0.00" },
  { key: "over_90", label: "Over 90 days", count: 1, amount: "226.00" },
];

function invoice(n: number, extra: Record<string, unknown> = {}) {
  return {
    kind: "invoice",
    id: `aaaaaaaa-0000-4000-8000-00000000000${n}`,
    number: `INV-000${n}`,
    number_display: `INV-000${n}`,
    revision: 0,
    revised: false,
    overdue: true,
    status: "sent",
    status_label: "Sent",
    is_opening: false,
    customer: { id: "c1", name: "ON Customer Ltd" },
    reference: "",
    date: "2026-08-01",
    due_date: "2026-08-31",
    total: "452.00",
    amount_paid: "0.00",
    amount_due: "452.00",
    url: `/o/${ORG}/sales/invoices/aaaaaaaa-0000-4000-8000-00000000000${n}`,
    ...extra,
  };
}

async function mockInvoiceList(page: Page) {
  await page.route(`**/api/v1/o/${ORG}/invoices?*`, (route) => {
    const tab = new URL(route.request().url()).searchParams.get("tab") ?? "all";
    const rows = tab === "overdue" ? [invoice(1), invoice(2), invoice(3)] : [invoice(1)];
    return route.fulfill({
      json: {
        count: rows.length,
        page: 1,
        pages: 1,
        page_size: 50,
        tab,
        sort: ["-date"],
        show_voided: false,
        as_of: "2026-09-30",
        counts: {},
        tabs: [
          { key: "all", label: "All", count: 9, amount: "6780.00", gated: false },
          ...tiles.map(({ key, label, count, amount }) => ({
            key,
            label,
            count,
            amount,
            gated: false,
          })),
          { key: "paid", label: "Paid", count: 1, amount: "113.00", gated: false },
          { key: "credit_notes", label: "Credit notes", count: 2, amount: "169.50", gated: false },
          { key: "void", label: "Void", count: 1, amount: "226.00", gated: false },
        ],
        results: rows,
      },
    });
  });
  await page.route(`**/api/v1/o/${ORG}/views?*`, (route) => route.fulfill({ json: [] }));
}

async function mockOverview(page: Page, { agingFailures = 0 } = {}) {
  await mockCsrf(page);
  let failures = agingFailures;
  await page.route(`**/api/v1/o/${ORG}/sales/overview*`, (route) => {
    const section = new URL(route.request().url()).searchParams.get("section");
    if (section === "aging" && failures > 0) {
      failures -= 1;
      return route.fulfill({
        status: 500,
        headers: { "X-Request-ID": "req-gap05-0009" },
        json: { detail: "Server error" },
      });
    }
    const body =
      section === "tiles"
        ? { as_of: "2026-09-30", tiles }
        : section === "aging"
          ? { as_of: "2026-09-30", aging }
          : section === "quotes"
            ? {
                as_of: "2026-09-30",
                quotes: [{ key: "sent", label: "Sent", count: 2, amount: "452.00" }],
              }
            : {
                as_of: "2026-09-30",
                top_customers: [
                  {
                    id: "c1",
                    name: "ON Customer Ltd",
                    owed: "3582.00",
                    overdue: "2452.00",
                    invoices: 3,
                  },
                ],
              };
    return route.fulfill({ json: body });
  });
  await mockInvoiceList(page);
}

test("sales overview is the shared OverviewPage (gap-22)", async ({ page }) => {
  await mockOverview(page);
  await page.goto(`/o/${ORG}/sales`);
  const root = page.locator("[data-component=overview-page]");
  await expect(root).toHaveAttribute("data-overview", "sales");
  await expect(page.getByRole("heading", { level: 1, name: "Sales overview" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Quotes" })).toContainText("2 quotes");
});

test("a tile opens the invoices list on the same tab with the same count (gap-06)", async ({
  page,
}) => {
  await mockOverview(page);
  await page.goto(`/o/${ORG}/sales`);
  await page.getByRole("link", { name: "Overdue: 3 invoices, $2,678.00" }).click();
  await expect(page).toHaveURL(`/o/${ORG}/sales/invoices?tab=overdue`);
  const tab = page.getByRole("tab", { name: "Overdue (3)" });
  await expect(tab).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("[data-invoice-row]")).toHaveCount(3);
});

test("a card answering 500 shows Try again and the reference; Try again recovers (gap-05)", async ({
  page,
}) => {
  await mockOverview(page, { agingFailures: 1 });
  await page.goto(`/o/${ORG}/sales`);
  const card = page.getByRole("region", { name: "Money coming in" });
  const alert = card.getByRole("alert");
  await expect(alert).toContainText("Money coming in couldn't be loaded");
  await expect(alert).toContainText("Reference: req-gap05-0009");
  await expect(alert).not.toContainText(/unable to load/i);
  await expect(page.getByRole("link", { name: /Overdue: 3 invoices/ })).toBeVisible();
  await alert.getByRole("button", { name: "Try again" }).click();
  await expect(
    card.getByRole("img", { name: "Money coming in by age: $4,825.00 owed" }),
  ).toBeVisible();
  await expect(card.getByRole("alert")).toHaveCount(0);
});
