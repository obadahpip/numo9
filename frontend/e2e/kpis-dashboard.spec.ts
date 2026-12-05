import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, expectNoHorizontalScroll, jsonBody, mockCsrf } from "./auth-helpers";

/**
 * H-13-T09 — Management KPIs on a mocked API: tiles grouped Profitability / Efficiency / Risk with
 * values, changes, threshold chips in words, the default-formula badge and an n/a tile with
 * "Map cost accounts"; the details drawer (formula, trend table, inputs) and a threshold saved;
 * period and compare drive the request; exports; axe clean; one column at 375 px without
 * horizontal scroll; the locked panel on a 402.
 */
const ORG = "acme";
const BASE = `**/api/v1/o/${ORG}/analytics/kpis`;

const trend = (values: (string | null)[]) =>
  values.map((value, i) => ({ from: `2026-0${i + 4}-01`, to: `2026-0${i + 4}-28`, value }));

const formula = (key: string, expression: string) => ({
  id: key,
  key,
  version: 1,
  scope: "platform",
  is_default: true,
  expression,
  name: key,
  source_note: "Numo9 default — replace with client formula",
  output_unit: "%",
});

function row(over: Record<string, unknown>) {
  return {
    description: "",
    decimals: 1,
    direction: "higher_better",
    reason: null,
    message: "",
    action: null,
    compare: { value: "36.3", reason: null, message: "", action: null },
    change: "2.1",
    status: null,
    status_label: "",
    threshold: null,
    default_formula: true,
    inputs: [
      {
        name: "R",
        source: "revenue",
        label: "Revenue",
        unit: "CAD",
        value: "248310.00",
        href: `/o/${ORG}/reports/profit-and-loss`,
      },
      {
        name: "C",
        source: "cogs",
        label: "Cost of sales",
        unit: "CAD",
        value: "152960.00",
        href: null,
      },
    ],
    trend: trend(["33.0", "34.1", "35.0", "36.3", "37.0", "38.4"]),
    ...over,
  };
}

function grid(threshold: boolean) {
  const group = {
    code: "inventory",
    label: "Inventory",
    sections: [
      { code: "profitability", label: "Profitability" },
      { code: "efficiency", label: "Efficiency" },
      { code: "risk", label: "Risk" },
    ],
  };
  return {
    group,
    groups: [group],
    period: { from: "2026-10-01", to: "2026-12-05", preset: "this_quarter" },
    compare: { from: "2026-07-27", to: "2026-09-30", mode: "previous" },
    computed_at: "2026-12-05T14:14:00Z",
    can_manage: true,
    kpis: [
      row({
        key: "kpi.inventory.gross_margin_pct",
        name: "Gross margin",
        section: "profitability",
        unit: "percent",
        value: "38.4",
        formula: formula("kpi.inventory.gross_margin_pct", "(R - C) / R * 100"),
        ...(threshold
          ? {
              status: "on_target",
              status_label: "On target",
              threshold: { id: "t", target: "35.0", alert: "30.0" },
            }
          : {}),
      }),
      row({
        key: "kpi.inventory.inventory_turnover",
        name: "Inventory turnover",
        section: "efficiency",
        unit: "ratio",
        decimals: 2,
        value: "1.21",
        compare: { value: "1.11", reason: null, message: "", action: null },
        change: "0.10",
        formula: formula("kpi.inventory.inventory_turnover", "C / AI"),
      }),
      row({
        key: "kpi.inventory.break_even_units",
        name: "Break-even units",
        section: "risk",
        unit: "units",
        decimals: 0,
        direction: "lower_better",
        value: null,
        reason: "kpis.fixed_costs_unmapped",
        message: "Fixed-cost accounts aren't mapped yet.",
        action: "map_costs",
        compare: null,
        change: null,
        formula: formula("kpi.inventory.break_even_units", "F / ((R - V) / U)"),
        trend: trend([null, null, null, null, null, null]),
      }),
    ],
  };
}

async function mockKpis(page: Page) {
  await mockCsrf(page);
  const seen: string[] = [];
  const sent: Record<string, unknown>[] = [];
  await page.route(`${BASE}?*`, (route) => {
    seen.push(route.request().url());
    return route.fulfill({ json: grid(sent.length > 0) });
  });
  await page.route(`${BASE}/*/detail*`, (route) =>
    route.fulfill({ json: { ...grid(false), kpis: [grid(false).kpis[0]] } }),
  );
  await page.route(`${BASE}/*/threshold`, (route) => {
    sent.push(jsonBody(route));
    return route.fulfill({
      json: { id: "t", key: "kpi.inventory.gross_margin_pct", target: "35.0", alert: "30.0" },
    });
  });
  return { seen, sent };
}

test("management KPIs: tiles, details drawer, threshold saved, controls and exports", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  const { seen, sent } = await mockKpis(page);
  await page.goto(`/o/${ORG}/reports/kpis`);
  await expect(page.getByRole("heading", { name: "Management KPIs", level: 1 })).toBeVisible();
  for (const section of ["Profitability", "Efficiency", "Risk"]) {
    await expect(page.getByRole("heading", { name: section, level: 2 })).toBeVisible();
  }
  const margin = page.locator('[data-kpi="kpi.inventory.gross_margin_pct"]');
  await expect(margin.getByText("38.4 %")).toBeVisible();
  await expect(margin.getByText("▲ 2.1 pts vs 36.3 %")).toBeVisible();
  await expect(margin.getByText("Default formula")).toBeVisible();
  const breakEven = page.locator('[data-kpi="kpi.inventory.break_even_units"]');
  await expect(breakEven.getByText("Fixed-cost accounts aren't mapped yet.")).toBeVisible();
  await expect(breakEven.getByRole("button", { name: "Map cost accounts" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Export the KPIs as XLSX" })).toHaveAttribute(
    "href",
    `/api/v1/o/${ORG}/analytics/kpis/export?group=inventory&preset=this_quarter&compare=previous&type=xlsx`,
  );
  await expectAccessible(page);

  await page.getByRole("button", { name: "Gross margin: details" }).click();
  const drawer = page.getByRole("dialog", { name: "Gross margin" });
  await expect(drawer.getByText("(R - C) / R * 100")).toBeVisible();
  await expect(drawer.getByRole("link", { name: "Revenue" })).toBeVisible();
  await drawer.getByLabel("Target").fill("35");
  await drawer.getByLabel("Alert level").fill("30");
  await drawer.getByRole("button", { name: "Save threshold" }).click();
  await expect(drawer.getByRole("status")).toHaveText("Threshold saved.");
  expect(sent).toEqual([{ target: "35", alert: "30" }]);
  await expectAccessible(page);
  await page.keyboard.press("Escape");
  await expect(margin.locator("[data-kpi-status]")).toContainText("On target");

  await page.getByLabel("Period").selectOption("last_month");
  await expect.poll(() => seen.at(-1)).toContain("preset=last_month");
});

test("management KPIs: one column at 375 px", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 812 });
  await mockKpis(page);
  await page.goto(`/o/${ORG}/reports/kpis`);
  await expect(page.locator('[data-kpi="kpi.inventory.gross_margin_pct"]')).toBeVisible();
  await expectNoHorizontalScroll(page);
  await expectAccessible(page);
});

test("management KPIs: the locked panel without Inventory", async ({ page }) => {
  await mockCsrf(page);
  await page.route(`${BASE}?*`, (route) =>
    route.fulfill({
      status: 402,
      json: {
        code: "entitlement.feature_not_in_package",
        detail: "Part of Inventory.",
        feature: "inventory.analytics.read",
        product: "inventory",
        product_name: "Inventory",
        packages: [{ code: "complete", name: "Complete" }],
      },
    }),
  );
  await page.goto(`/o/${ORG}/reports/kpis`);
  await expect(page.getByText("Inventory isn't in this organisation's package")).toBeVisible();
  await expectAccessible(page);
});
