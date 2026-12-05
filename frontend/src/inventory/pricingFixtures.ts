/** Fixtures for the margins & pricing tests (H-12): the October figures of the backend tests
 * (tests/pricing_helpers.py) as the API returns them. */
import type { MarginRow, Margins, Scenario, ScenarioLine } from "./pricingApi";

export function marginRow(over: Partial<MarginRow> = {}): MarginRow {
  return {
    key: "cat-chairs", code: "", name: "Chairs", costed: true, units: "14", revenue: "1680.00",
    cogs: "840.00", gross_profit: "840.00", gm_pct: "50.0", variable_costs: "177.20",
    costs: { commission: "100.80", payment_processing: "44.40", packaging: "32.00" },
    cm: "662.80", cm_pct: "39.5", price_per_unit: "120.00", gp_per_unit: "60.00",
    cm_per_unit: "47.34", ...over,
  }; // prettier-ignore
}

export function margins(over: Partial<Margins> = {}): Margins {
  return {
    period: { from: "2026-10-01", to: "2026-12-05", preset: "this_quarter" },
    group: "category",
    rows: [
      marginRow({ key: "cat-dining", name: "Dining", units: "2", revenue: "1800.00", cogs: "1080.00",
        gross_profit: "720.00", gm_pct: "40.0", variable_costs: "157.00", cm: "563.00",
        cm_pct: "31.3", cm_per_unit: "281.50" }),
      marginRow(),
      marginRow({ key: null, code: "", name: "", costed: false, units: "1", revenue: "50.00",
        cogs: "0.00", gross_profit: "50.00", gm_pct: "100.0", variable_costs: "4.25",
        cm: "45.75", cm_pct: "91.5", cm_per_unit: "45.75" }),
    ],
    totals: marginRow({ key: null, name: "", units: "27", revenue: "4430.00", cogs: "2370.00",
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
      "inventory.contribution_margin": {
        id: "f1", key: "inventory.contribution_margin", version: 1, scope: "platform",
        is_default: true,
      },
    },
    ...over,
  }; // prettier-ignore
}

export function scenarioLine(over: Partial<ScenarioLine> = {}): ScenarioLine {
  return {
    item: { id: "i-chair", code: "CH-100", name: "Oak dining chair", status: "active" },
    current_price: "120.00", change_type: "pct", change_value: "-10", elasticity: "-1.5",
    rounding: "99", expected_units: null, unit_cost: "60.000000",
    baseline: { units: "14", revenue: "1680.00", cogs: "840.00", variable_costs: "177.20",
      cm: "662.80" },
    projected: { price: "107.99", units: "16.1018", revenue: "1738.83", cogs: "966.11",
      variable_costs: "204.80", cm: "567.92" },
    delta_price: "-12.01", delta_cm: "-94.88", warnings: [], ...over,
  }; // prettier-ignore
}

export function scenario(over: Partial<Scenario> = {}): Scenario {
  return {
    id: "scn-1", name: "Winter markdown", status: "draft", source: "manual",
    baseline: { from: "2026-10-01", to: "2026-10-31" },
    price_list: { id: "pl-retail", name: "Retail", currency: "CAD" }, currency: "CAD", notes: "",
    projected_on: "2026-11-01",
    totals: {
      baseline: { units: "16", revenue: "3480.00", cogs: "1920.00", variable_costs: "334.20",
        cm: "1225.80" },
      projected: { units: "18.1018", revenue: "3638.83", cogs: "2046.11", variable_costs: "379.80",
        cm: "1212.92" },
      delta_cm: "-12.88", delta_cm_pct: "-1.1", lines: 2, warnings: 1,
    },
    applied: null, created_at: "2026-11-01T10:00:00Z", estimate: true,
    lines: [
      scenarioLine(),
      scenarioLine({
        item: { id: "i-lamp", code: "LMP-30", name: "Brass floor lamp", status: "active" },
        current_price: "90.00", change_type: "target_price", change_value: "64.99",
        elasticity: "-2", rounding: "none", unit_cost: "66.400000",
        baseline: { units: "10", revenue: "900.00", cogs: "450.00", variable_costs: "121.50",
          cm: "328.50" },
        projected: { price: "64.99", units: "15.5578", revenue: "1011.10", cogs: "700.10",
          variable_costs: "161.01", cm: "149.99" },
        delta_price: "-25.01", delta_cm: "-178.51",
        warnings: [{ code: "below_landed_cost", severity: "warning",
          params: { price: "64.99", cost: "66.40" },
          message: "Below landed cost: 64.99 is under the unit cost 66.40." }],
      }),
    ],
    disclaimer:
      "Projections are estimates based on the baseline period, your elasticity and today's costs and variable cost rules. They are not forecasts, and no price changes until the scenario is applied.",
    ...over,
  }; // prettier-ignore
}
