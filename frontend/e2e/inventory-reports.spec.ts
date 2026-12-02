import { expect, test } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-07-T15 — stock reports in the shared runner on a mocked API: the inventory valuation opens as
 * at a date with group by and location, shows no book switch, its tie-out footer and the green
 * "Ties to the GL" card; each export (PDF / XLSX / CSV) is requested with the screen's parameters
 * and the mocked CSV (the engine's file of the same run) carries the screen's totals; axe passes.
 */
const ORG = "acme";
const REPORTS = `**/api/v1/o/${ORG}/reports`;
const VALUATION = {
  id: "inventory_valuation",
  slug: "inventory-valuation",
  name: "Inventory valuation",
  description:
    "Stock quantity and value as at a date by item, category or location, tied to the GL.",
  category: "inventory",
  feature: "inventory.items.read",
  product: "inventory",
  product_name: "Inventory",
  params: [
    { name: "as_of", kind: "date", default: null, choices: [], required: false },
    {
      name: "group_by",
      kind: "choice",
      default: "item",
      choices: ["item", "category", "location"],
      required: false,
    },
    { name: "location", kind: "text", default: null, choices: [], required: false },
  ],
  available: true,
  favourite: false,
};
const total = (key: string, label: string, values: (string | null)[]) => ({
  key,
  label,
  kind: "total",
  level: 0,
  values,
  drill: null,
  notes: {},
});
const BODY = {
  report: "inventory_valuation",
  params: { as_of: "2026-11-30", group_by: "item", location: null },
  columns: [
    { key: "quantity", label: "Quantity" },
    { key: "unit_cost", label: "Unit cost" },
    { key: "value", label: "Value" },
  ],
  rows: [
    {
      key: "method",
      label: "Costing method: Moving average",
      kind: "text",
      level: 0,
      values: [],
      drill: null,
      notes: {},
    },
    {
      key: "item:1",
      label: "CH-100 · Oak dining chair — Moving average",
      kind: "row",
      level: 0,
      values: ["23.00", "18.40", "423.20"],
      drill: null,
      notes: {},
    },
    {
      key: "item:2",
      label: "TB-200 · Maple table — Moving average",
      kind: "row",
      level: 0,
      values: ["41.00", "62.10", "2546.10"],
      drill: null,
      notes: {},
    },
  ],
  totals: [
    total("total", "Total stock value", ["64.00", null, "2969.30"]),
    total("gl", "GL inventory balance", [null, null, "2969.30"]),
    total("difference", "Difference (stock value − GL)", [null, null, "0.00"]),
  ],
  header: {
    title: "Inventory valuation",
    display_name: "Maple & Pine Supply Co.",
    legal_name: "",
    period_label: "As at 30 Nov 2026",
    status_label: "",
    basis_label: "Basis: Accrual (organisation default)",
    book_label: "Accounting book",
  },
  notes: "",
  unplaced_notes: [],
  alerts: [],
};

test("inventory valuation: no book switch, tie-out, exports = screen", async ({ page }) => {
  await mockCsrf(page);
  const exported: string[] = [];
  await page.route(REPORTS, (r) =>
    r.fulfill({
      json: {
        categories: [{ key: "inventory", reports: [VALUATION] }],
        favourites: [],
        drafts: [],
        published: [],
        custom: [],
      },
    }),
  );
  await page.route(`${REPORTS}/inventory-valuation/run*`, (r) => r.fulfill({ json: BODY }));
  await page.route(`**/api/v1/o/${ORG}/inventory/locations*`, (r) =>
    r.fulfill({ json: { results: [], counts: {} } }),
  );
  await page.route(`${REPORTS}/inventory-valuation/export*`, (r) => {
    exported.push(r.request().url());
    // The engine's export of the same run (K-01): the screen's rows and totals.
    return r.fulfill({
      contentType: "text/csv",
      body: "﻿Item,Quantity,Unit cost,Value\nTotal stock value,64.00,,2969.30\nGL inventory balance,,,2969.30\n",
    });
  });
  await page.goto(`/o/${ORG}/reports/inventory-valuation?as_of=2026-11-30`);
  await expect(page.getByRole("heading", { name: "Inventory valuation", level: 1 })).toBeVisible();
  await expect(page.getByRole("group", { name: "Book" })).toHaveCount(0);
  await expect(page.locator("[data-tie-out=ties]")).toContainText("Ties to the GL");
  const table = page.getByRole("table", { name: "Inventory valuation" });
  await expect(table.getByText("Total stock value")).toBeVisible();
  await expect(table.getByText("$2,969.30").first()).toBeVisible();
  await expectAccessible(page);
  await page.getByText("Export", { exact: true }).click();
  for (const name of [/PDF/, /XLSX/, /CSV/]) {
    const href = await page.getByRole("link", { name }).getAttribute("href");
    const url = new URL(href!, "http://x");
    expect(url.searchParams.get("as_of")).toBe("2026-11-30");
    expect(url.searchParams.get("group_by")).toBe("item");
  }
  const csvHref = await page.getByRole("link", { name: /CSV/ }).getAttribute("href");
  const text = await page.evaluate((href) => fetch(href!).then((r) => r.text()), csvHref);
  expect(text).toContain("Total stock value,64.00,,2969.30");
  expect(exported).toHaveLength(1);
});
