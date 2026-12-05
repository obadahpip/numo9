import { expect, test, type Page } from "@playwright/test";

import { expectAccessible, mockCsrf } from "./auth-helpers";

/**
 * H-12-T12 — flow F3 "Price what-if" on a mocked API: Margins & pricing grouped by SKU → New
 * scenario → the editor (Estimate label, side by side with signed deltas, guard rail "Below landed
 * cost", sticky totals, disclaimer) → +5 % on the selected line with elasticity −1 → Save and
 * project; the elasticity explainer; axe on the editor and with the explainer open.
 */
const ORG = "acme";
const API = `**/api/v1/o/${ORG}`;
const figures = (units: string, revenue: string, cm: string) => ({
  units, revenue, cogs: "0.00", variable_costs: "0.00", cm,
}); // prettier-ignore
const line = (over: Record<string, unknown> = {}) => ({
  item: { id: "i-chair", code: "CH-100", name: "Oak dining chair", status: "active" },
  current_price: "120.00", change_type: "pct", change_value: "0", elasticity: "0",
  rounding: "none", expected_units: null, unit_cost: "60.000000",
  baseline: figures("14", "1680.00", "662.80"), projected: { ...figures("14", "1680.00", "662.80"),
  price: "120.00" }, delta_price: "0.00", delta_cm: "0.00", warnings: [], ...over,
}); // prettier-ignore
const LAMP = line({
  item: { id: "i-lamp", code: "LMP-30", name: "Brass floor lamp", status: "active" },
  current_price: "90.00", change_type: "target_price", change_value: "64.99", elasticity: "-2",
  unit_cost: "66.400000", baseline: figures("10", "900.00", "328.50"),
  projected: { ...figures("15.5578", "1011.10", "149.99"), price: "64.99" },
  delta_price: "-25.01", delta_cm: "-178.51",
  warnings: [{ code: "below_landed_cost", severity: "warning", params: {},
    message: "Below landed cost: 64.99 is under the unit cost 66.40." }],
}); // prettier-ignore
const scenario = (lines: unknown[]) => ({
  id: "scn-1", name: "Margins & pricing", status: "draft", source: "manual",
  baseline: { from: "2026-10-01", to: "2026-12-05" },
  price_list: { id: "pl", name: "Retail", currency: "CAD" }, currency: "CAD", notes: "",
  projected_on: "2026-12-05", applied: null, created_at: "2026-12-05T10:00:00Z", estimate: true,
  totals: { baseline: figures("24", "2580.00", "991.30"), projected: figures("29.5", "2780.00",
    "900.00"), delta_cm: "-91.30", delta_cm_pct: "-9.2", lines: 2, warnings: 1 },
  lines,
  disclaimer: "Projections are estimates based on the baseline period, your elasticity and today's costs and variable cost rules. They are not forecasts, and no price changes until the scenario is applied.",
}); // prettier-ignore
const marginRow = (key: string, code: string, name: string) => ({
  key, code, name, costed: true, units: "14", revenue: "1680.00", cogs: "840.00",
  gross_profit: "840.00", gm_pct: "50.0", variable_costs: "177.20", costs: {}, cm: "662.80",
  cm_pct: "39.5", price_per_unit: "120.00", gp_per_unit: "60.00", cm_per_unit: "47.34",
}); // prettier-ignore

async function mockApi(page: Page, patches: unknown[], posts: unknown[]): Promise<void> {
  await mockCsrf(page);
  await page.route(`${API}/inventory/analytics/margins?*`, (r) =>
    r.fulfill({
      json: {
        period: { from: "2026-10-01", to: "2026-12-05", preset: "this_quarter" },
        group: new URL(r.request().url()).searchParams.get("group"),
        rows: [marginRow("i-chair", "CH-100", "Oak dining chair"),
               marginRow("i-lamp", "LMP-30", "Brass floor lamp")],
        totals: marginRow("", "", ""), waterfall: [], formulas: {},
      },
    }),
  ); // prettier-ignore
  await page.route(`${API}/inventory/price-scenarios`, (r) => {
    posts.push(r.request().postDataJSON());
    return r.fulfill({ status: 201, json: scenario([line(), LAMP]) });
  });
  await page.route(`${API}/inventory/price-scenarios/scn-1`, (r) => {
    if (r.request().method() === "PATCH") {
      patches.push(r.request().postDataJSON());
      return r.fulfill({
        json: scenario([
          line({ change_value: "5", elasticity: "-1", projected: { ...figures("13.3", "1676.64",
            "700.00"), price: "126.00" }, delta_price: "6.00", delta_cm: "37.20" }),
          LAMP,
        ]),
      }); // prettier-ignore
    }
    return r.fulfill({ json: scenario([line(), LAMP]) });
  });
}

test("F3 price what-if: margins → scenario → +5 % with elasticity → projected", async ({
  page,
}) => {
  const patches: unknown[] = [];
  const posts: unknown[] = [];
  await mockApi(page, patches, posts);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`/o/${ORG}/inventory/analytics/margins`);
  await page.getByRole("button", { name: "SKU" }).click();
  await expect(page.getByTestId("margins-table")).toContainText("CH-100 Oak dining chair");
  await page.getByRole("button", { name: "New scenario" }).click();
  await expect(page).toHaveURL(new RegExp(`/o/${ORG}/inventory/pricing/scenarios/scn-1$`));
  expect(posts[0]).toMatchObject({ items: ["i-chair", "i-lamp"] });

  await expect(page.getByText("Estimate", { exact: true })).toBeVisible();
  const lines = page.getByTestId("scenario-lines");
  const lamp = lines.locator("tr[data-line='LMP-30']");
  await expect(lamp).toContainText("−$25.01");
  await expect(lamp.locator("[data-warning='below_landed_cost']")).toContainText(
    "Below landed cost",
  );
  await expect(page.getByTestId("disclaimer")).toContainText("They are not forecasts");
  await expect(page.getByTestId("scenario-totals")).toContainText("CM $991.30 → $900.00");
  await expectAccessible(page);

  await page.getByRole("button", { name: "What is elasticity?" }).click();
  await expect(page.getByRole("dialog", { name: "Elasticity" })).toBeVisible();
  await expectAccessible(page);
  await page.keyboard.press("Escape");

  await lines.getByRole("checkbox", { name: "Select CH-100 Oak dining chair" }).click();
  await page.getByRole("textbox", { name: "Value" }).fill("5");
  await page.getByRole("textbox", { name: "Elasticity" }).fill("-1");
  await page.getByRole("button", { name: "Set on 1 line" }).click();
  await expect(lines.locator("tr[data-line='CH-100']")).toContainText("+$6.00");
  expect(patches[0]).toEqual({
    set: { change_type: "pct", change_value: "5", elasticity: "-1", rounding: "none",
      items: ["i-chair"] },
  }); // prettier-ignore
});
