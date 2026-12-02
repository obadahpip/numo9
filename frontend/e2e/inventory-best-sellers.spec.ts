import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-09-T09 — best sellers on a mocked API: the segmented metric (Revenue → Margin $ re-queries),
 * the period picker, the horizontal bar chart and its data-table toggle, ABC chips, rank movement
 * arrows (▲ / ▼ / = / new with screen-reader words), the "As of" stamp with Refresh, the drill to
 * the invoice lines (total = the figure) and the empty state; the page passes axe.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const row = (
  rank: number,
  code: string,
  name: string,
  movement: number | null,
  revenue: string,
  abc: string,
  over: Record<string, unknown> = {},
) => ({
  rank,
  previous_rank: movement === null ? null : rank + movement,
  movement,
  item: { id: `i-${code}`, code, name, type: "tracked" },
  qty: "10",
  revenue,
  cogs: "100.00",
  margin: (Number(revenue) - 100).toFixed(2),
  margin_pct: "50.0",
  value: revenue,
  abc,
  ...over,
});
const body = (rows: unknown[], over: Record<string, unknown> = {}) => ({
  metric: "revenue",
  preset: "this_quarter",
  period: { from: "2026-10-01", to: "2026-12-02" },
  previous: { from: "2026-07-30", to: "2026-09-30" },
  direction: "top",
  limit: 10,
  as_of: "2026-12-02T07:10:00Z",
  updated_at: "2026-12-02T12:00:00Z",
  totals: { items: rows.length, qty: "40", revenue: "1040.00", cogs: "201.00" },
  abc: {
    thresholds: { a: "80.00", b: "15.00", c: "5.00" },
    summary: {
      A: { items: 3, revenue: "850.00", share: "81.7" },
      B: { items: 2, revenue: "190.00", share: "18.3" },
      C: { items: 0, revenue: "0.00", share: "0.0" },
    },
  },
  rows,
  ...over,
});
const RANKED = [
  row(1, "CH-100", "Oak dining chair", 1, "500.00", "A"),
  row(2, "INST", "Assembly service", 2, "200.00", "A", {
    item: { id: "i-INST", code: "INST", name: "Assembly service", type: "service" },
    cogs: null,
    margin: null,
    margin_pct: null,
  }),
  row(3, "TB-200", "Oak table", 0, "150.00", "A"),
  row(4, "PT-500", "Wood stain", null, "100.00", "B"),
  row(5, "LMP-30", "Brass floor lamp", -4, "90.00", "B"),
];
const MARGIN = [
  row(1, "CH-100", "Oak dining chair", 1, "500.00", "A", { value: "375.00" }),
  row(2, "TB-200", "Oak table", 1, "150.00", "A", { value: "110.00" }),
];
const LINES = {
  period: { from: "2026-10-01", to: "2026-12-02" },
  count: 2,
  totals: { qty: "1", revenue: "150.00" },
  lines: [
    {
      date: "2026-11-05",
      kind: "invoice",
      kind_label: "Invoice",
      document_type: "sales.invoice",
      document_id: "inv-1",
      document_number: "INV-0447",
      href: `/o/${ORG}/sales/invoices/inv-1`,
      customer: { id: "c1", name: "Lakeview Hotel" },
      item: { id: "i-TB-200", code: "TB-200", name: "Oak table" },
      location: "MAIN",
      qty: "2",
      revenue: "300.00",
      cogs: "80.00",
      margin: "220.00",
    },
    {
      date: "2026-11-20",
      kind: "credit_note",
      kind_label: "Credit note",
      document_type: "sales.credit_note",
      document_id: "cn-1",
      document_number: "CN-0031",
      href: `/o/${ORG}/sales/credit-notes/cn-1`,
      customer: { id: "c1", name: "Lakeview Hotel" },
      item: { id: "i-TB-200", code: "TB-200", name: "Oak table" },
      location: "MAIN",
      qty: "-1",
      revenue: "-150.00",
      cogs: "-40.00",
      margin: "-110.00",
    },
  ],
};

async function mockLookups(page: Page): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/inventory/categories*`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`${API}/inventory/locations*`, (r) =>
    r.fulfill({ json: { results: [], counts: { active: 0, archived: 0 } } }),
  );
  await page.route(`${API}/inventory/price-lists*`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`${API}/contacts?*`, (r) =>
    r.fulfill({ json: { results: [], count: 0, next_offset: null, role_counts: {} } }),
  );
}

test("best sellers: metric, chart ⇄ table, movement, ABC, drill, refresh", async ({ page }) => {
  await mockLookups(page);
  const queries: string[] = [];
  let refreshed = false;
  await page.route(`${API}/inventory/analytics/rankings?*`, (r) => {
    const url = new URL(r.request().url());
    queries.push(url.search);
    const margin = url.searchParams.get("metric") === "margin";
    return r.fulfill({
      json: margin
        ? body(MARGIN, { metric: "margin" })
        : body(RANKED, refreshed ? { as_of: "2026-12-02T15:30:00Z" } : {}),
    });
  });
  await page.route(`${API}/inventory/analytics/rankings/lines?*`, (r) =>
    r.fulfill({ json: LINES }),
  );
  await page.route(`${API}/inventory/analytics/refresh`, (r) => {
    refreshed = true;
    return r.fulfill({
      json: {
        status: "done",
        job: null,
        rows: 5,
        as_of: "2026-12-02T15:30:00Z",
        updated_at: null,
        duration_ms: 40,
      },
    });
  });

  await page.goto(`/o/${ORG}/inventory/analytics/best-sellers`);
  await expect(page.getByRole("heading", { name: "Best sellers", level: 1 })).toBeVisible();
  await expect(page.getByTestId("as-of")).toContainText("As of 2 Dec 2026");
  await expect(page.getByRole("img", { name: /Revenue by item/ })).toBeVisible();
  const table = page.getByTestId("rankings-table");
  await expect(table.locator("tr[data-rank]")).toHaveCount(5);
  await expect(table.locator("tr[data-rank='1']")).toContainText("Up 1");
  await expect(table.locator("tr[data-rank='5']")).toContainText("Down 4");
  await expect(table.locator("tr[data-rank='3']")).toContainText("Same rank");
  await expect(table.locator("tr[data-rank='4']")).toContainText("new");
  await expect(table.locator("tr[data-rank='2']")).toContainText("n/a");
  await expect(table.getByLabel("Class A")).toHaveCount(3);
  await expect(page.locator("[data-abc=A]")).toContainText("Up to 80 % of revenue — 3 items");
  expect(queries[0]).toContain("metric=revenue");
  expect(queries[0]).toContain("preset=this_quarter");
  await expectAccessible(page);

  // Export links carry the same parameters.
  await expect(page.getByRole("link", { name: "Export CSV" })).toHaveAttribute(
    "href",
    /analytics\/rankings\/export\?metric=revenue&preset=this_quarter.*type=csv/,
  );

  // Table view: the chart goes away, the same rows stay.
  await page.getByRole("group", { name: "View" }).getByRole("button", { name: "Table" }).click();
  await expect(page.getByRole("img", { name: /Revenue by item/ })).toHaveCount(0);
  await expect(table.locator("tr[data-rank]")).toHaveCount(5);

  // Margin $: a new query, services left out by the API.
  await page
    .getByRole("group", { name: "Rank by" })
    .getByRole("button", { name: "Margin $" })
    .click();
  await expect(table.locator("tr[data-rank]")).toHaveCount(2);
  expect(queries.at(-1)).toContain("metric=margin");

  // Drill: the lines behind the table's figure, total = the figure.
  await page.getByRole("button", { name: "Show the lines of TB-200 Oak table" }).click();
  const drawer = page.getByRole("dialog", { name: "TB-200 Oak table — lines" });
  await expect(drawer).toContainText("2 lines · quantity 1 · revenue $150.00");
  await expect(drawer.getByRole("link", { name: "CN-0031" })).toHaveAttribute(
    "href",
    `/o/${ORG}/sales/credit-notes/cn-1`,
  );
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  // Refresh: the stamp moves.
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect.poll(() => refreshed).toBe(true);
});

test("best sellers: empty state", async ({ page }) => {
  await mockLookups(page);
  await page.route(`${API}/inventory/analytics/rankings?*`, (r) =>
    r.fulfill({ json: body([], { as_of: null }) }),
  );
  await page.goto(`/o/${ORG}/inventory/analytics/best-sellers`);
  await expect(page.getByRole("heading", { name: "No sales in this period" })).toBeVisible();
  await expect(page.getByTestId("as-of")).toContainText("Not rebuilt yet");
  await expectAccessible(page);
});
