/** Test fixtures of the management KPIs (H-13): cost-account mapping and KPI grid answers. */
import type { CostMapping, KpiGrid, KpiRow } from "./kpiApi";

export const account = (code: string, name: string, sub = 0) => ({
  id: `a-${code}`,
  code,
  name,
  subtype: "operating_expense",
  sub_accounts: sub,
});

export function costMapping(over: Partial<CostMapping> = {}): CostMapping {
  return {
    fixed: [],
    variable: [],
    choices: {
      accounts: [
        account("5400", "Rent"),
        account("6905", "Premises", 1),
        account("5100", "Freight out"),
      ],
      groups: [
        { subtype: "cost_of_sales", label: "Cost of sales" },
        { subtype: "operating_expense", label: "Operating expense" },
        { subtype: "amortisation", label: "Amortization" },
        { subtype: "other_expense", label: "Other expense" },
      ],
    },
    last_change: null,
    ...over,
  };
}

const trend = (values: (string | null)[]) =>
  values.map((value, i) => ({
    from: `2026-0${i + 4}-01`,
    to: `2026-0${i + 4}-28`,
    value,
  }));

export function kpiRow(over: Partial<KpiRow> = {}): KpiRow {
  return {
    key: "kpi.inventory.gross_margin_pct",
    name: "Gross margin",
    description: "Revenue less cost of sales, as a share of revenue.",
    section: "profitability",
    unit: "percent",
    decimals: 1,
    direction: "higher_better",
    value: "38.4",
    reason: null,
    message: "",
    action: null,
    compare: { value: "36.3", reason: null, message: "", action: null },
    change: "2.1",
    status: "on_target",
    status_label: "On target",
    threshold: { id: "t1", target: "35.0", alert: "30.0" },
    formula: {
      id: "f1",
      key: "kpi.inventory.gross_margin_pct",
      version: 1,
      scope: "platform",
      is_default: true,
      expression: "(R - C) / R * 100",
      name: "Gross margin",
      source_note: "Numo9 default — replace with client formula",
      output_unit: "%",
    },
    default_formula: true,
    inputs: [
      {
        name: "R",
        source: "revenue",
        label: "Revenue",
        unit: "CAD",
        value: "248310.00",
        href: "/o/acme/reports/profit-and-loss",
      },
      {
        name: "C",
        source: "cogs",
        label: "Cost of sales",
        unit: "CAD",
        value: "152960.00",
        href: "/o/acme/reports/profit-and-loss",
      },
    ],
    trend: trend(["33.0", "34.1", "35.0", "36.3", "37.0", "38.4"]),
    ...over,
  };
}

export function kpiGrid(over: Partial<KpiGrid> = {}): KpiGrid {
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
      kpiRow(),
      kpiRow({
        key: "kpi.inventory.dio",
        name: "Days inventory outstanding",
        section: "efficiency",
        unit: "days",
        direction: "lower_better",
        value: "54.5",
        compare: { value: "57.6", reason: null, message: "", action: null },
        change: "-3.1",
        status: "watch",
        status_label: "Watch",
        threshold: { id: "t2", target: "50.0", alert: "60.0" },
      }),
      kpiRow({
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
        compare: {
          value: null,
          reason: "kpis.fixed_costs_unmapped",
          message: "Fixed-cost accounts aren't mapped yet.",
          action: "map_costs",
        },
        change: null,
        status: null,
        status_label: "",
        threshold: null,
        trend: trend([null, null, null, null, null, null]),
      }),
    ],
    ...over,
  };
}
