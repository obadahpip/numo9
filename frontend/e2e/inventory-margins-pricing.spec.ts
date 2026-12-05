import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-12-T11 — Margins & pricing on a mocked API: the pivot grouped by category with the sticky
 * totals bar, drill from a category into its SKUs, SKU grouping with COGS "n/a" for a service,
 * the contribution waterfall as a chart ("−" cost labels, text summary) and as the table
 * alternative; axe on the page with the chart and with the table.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const row = (over: Record<string, unknown> = {}) => ({
  key: "cat-chairs", code: "", name: "Chairs", costed: true, units: "14", revenue: "1680.00",
  cogs: "840.00", gross_profit: "840.00", gm_pct: "50.0", variable_costs: "177.20",
  costs: { commission: "100.80", payment_processing: "44.40", packaging: "32.00" },
  cm: "662.80", cm_pct: "39.5", price_per_unit: "120.00", gp_per_unit: "60.00",
  cm_per_unit: "47.34", ...over,
}); // prettier-ignore
const body = (group: string, rows: unknown[]) => ({
  period: { from: "2026-10-01", to: "2026-12-05", preset: "this_quarter" },
  group,
  rows,
  totals: row({ key: null, name: "", units: "27", revenue: "4430.00", cogs: "2370.00",
    gross_profit: "2060.00", gm_pct: "46.5", variable_costs: "459.95", cm: "1600.05",
    cm_pct: "36.1", cm_per_unit: "59.26" }),
  waterfall: [
    { step: "revenue", kind: "total", amount: "4430.00" },
    { step: "cogs", kind: "cost", amount: "-2370.00" },
    { step: "gross_profit", kind: "total", amount: "2060.00" },
    { step: "freight_out", kind: "cost", amount: "-45.00" },
    { step: "commission", kind: "cost", amount: "-265.80" },
    { step: "payment_processing", kind: "cost", amount: "-113.15" },
    { step: "packaging", kind: "cost", amount: "-36.00" },
    { step: "contribution_margin", kind: "total", amount: "1600.05" },
  ],
  formulas: {
    "inventory.contribution_margin": { id: "f1", key: "inventory.contribution_margin",
      version: 1, scope: "platform", is_default: true },
  },
}); // prettier-ignore

async function mockApi(page: Page, queries: string[]): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/inventory/analytics/margins?*`, (r) => {
    const url = new URL(r.request().url());
    queries.push(url.search);
    if (url.searchParams.get("category") === "cat-chairs")
      return r.fulfill({
        json: body("sku", [row({ key: "i-chair", code: "CH-100", name: "Oak dining chair" })]),
      });
    if (url.searchParams.get("group") === "sku")
      return r.fulfill({
        json: body("sku", [
          row({ key: "i-chair", code: "CH-100", name: "Oak dining chair" }),
          row({ key: "i-dlv", code: "DLV", name: "Local delivery", costed: false, cogs: null }),
        ]),
      });
    return r.fulfill({
      json: body("category", [
        row({ key: "cat-dining", name: "Dining", cm: "563.00" }),
        row(),
        row({ key: null, name: "", costed: false, revenue: "50.00", cm: "45.75" }),
      ]),
    });
  });
}

test("margins & pricing: pivot, drill, totals, SKU grouping and the waterfall", async ({
  page,
}) => {
  const queries: string[] = [];
  await mockApi(page, queries);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/o/${ORG}/inventory/analytics/margins`);
  await expect(page.getByRole("heading", { name: "Margins & pricing", level: 1 })).toBeVisible();
  const table = page.getByTestId("margins-table");
  await expect(table.locator("tbody tr")).toHaveCount(3);
  await expect(table).toContainText("No category");
  await expect(page.getByTestId("totals")).toContainText("CM $1,600.05 (36.1 %)");
  expect(queries[0]).toContain("preset=this_quarter&group=category");
  await expect(page.getByTestId("waterfall")).toContainText("− Commissions");
  await expectAccessible(page);

  await table.getByRole("button", { name: "Show the items of Chairs" }).click();
  await expect(table.locator("tr[data-child='i-chair']")).toContainText("CH-100 Oak dining chair");
  await page.getByRole("button", { name: "Table" }).click();
  await expect(page.getByTestId("waterfall-table")).toContainText("− COGS");
  await expectAccessible(page);

  await page.getByRole("button", { name: "SKU" }).click();
  await expect(table.locator("tr[data-row='i-dlv']")).toContainText("n/a");
  await expect(page.getByRole("button", { name: "SKU" })).toHaveAttribute("aria-pressed", "true");
});
