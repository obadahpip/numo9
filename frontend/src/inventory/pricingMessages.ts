import { defineMessages } from "@/i18n";

/** Margins & pricing (H-12-T11 … T13, wireframes H-12.1 … H-12.5). */
export const pm = defineMessages({
  title: {
    id: "inventory.pricing.title",
    defaultMessage: "Margins & pricing",
    description: "Page heading: contribution margin analysis",
  },
  lead: {
    id: "inventory.pricing.lead",
    defaultMessage:
      "Profit per item, category, location or customer: from revenue through COGS and variable costs to contribution margin.",
    description: "Lead under the heading",
  },
  period: { id: "inventory.pricing.period", defaultMessage: "Period", description: "Label" },
  from: {
    id: "inventory.pricing.from",
    defaultMessage: "From",
    description: "Custom period start",
  },
  to: { id: "inventory.pricing.to", defaultMessage: "To", description: "Custom period end" },
  custom: {
    id: "inventory.pricing.custom",
    defaultMessage: "Custom dates",
    description: "Period preset: custom dates",
  },
  preset_this_month: {
    id: "inventory.pricing.preset.thisMonth",
    defaultMessage: "This month",
    description: "Period preset",
  },
  preset_last_month: {
    id: "inventory.pricing.preset.lastMonth",
    defaultMessage: "Last month",
    description: "Period preset",
  },
  preset_this_quarter: {
    id: "inventory.pricing.preset.thisQuarter",
    defaultMessage: "This quarter",
    description: "Period preset",
  },
  preset_last_quarter: {
    id: "inventory.pricing.preset.lastQuarter",
    defaultMessage: "Last quarter",
    description: "Period preset",
  },
  preset_ytd: {
    id: "inventory.pricing.preset.ytd",
    defaultMessage: "Year to date",
    description: "Period preset",
  },
  preset_last_90_days: {
    id: "inventory.pricing.preset.last90Days",
    defaultMessage: "Last 90 days",
    description: "Period preset",
  },
  preset_last_12_months: {
    id: "inventory.pricing.preset.last12Months",
    defaultMessage: "Last 12 months",
    description: "Period preset",
  },
  periodRange: {
    id: "inventory.pricing.periodRange",
    defaultMessage: "{from} – {to}",
    description: "The period's dates",
  },
  groupBy: { id: "inventory.pricing.groupBy", defaultMessage: "Group by", description: "Label" },
  group_sku: { id: "inventory.pricing.group.sku", defaultMessage: "SKU", description: "Grouping" },
  group_category: {
    id: "inventory.pricing.group.category",
    defaultMessage: "Category",
    description: "Grouping",
  },
  group_location: {
    id: "inventory.pricing.group.location",
    defaultMessage: "Location",
    description: "Grouping",
  },
  group_customer: {
    id: "inventory.pricing.group.customer",
    defaultMessage: "Customer",
    description: "Grouping",
  },
  noCategory: {
    id: "inventory.pricing.noCategory",
    defaultMessage: "No category",
    description: "Row of items without a category",
  },
  noLocation: {
    id: "inventory.pricing.noLocation",
    defaultMessage: "No location",
    description: "Row of sales without a location (services, credit notes without a return)",
  },
  colUnits: { id: "inventory.pricing.col.units", defaultMessage: "Units", description: "Column" },
  colRevenue: {
    id: "inventory.pricing.col.revenue",
    defaultMessage: "Revenue",
    description: "Column",
  },
  colCogs: { id: "inventory.pricing.col.cogs", defaultMessage: "COGS", description: "Column" },
  colGp: {
    id: "inventory.pricing.col.gp",
    defaultMessage: "Gross profit",
    description: "Column",
  },
  colGm: { id: "inventory.pricing.col.gm", defaultMessage: "GM %", description: "Column" },
  colVariable: {
    id: "inventory.pricing.col.variable",
    defaultMessage: "Variable costs",
    description: "Column: costs beyond COGS",
  },
  colCm: {
    id: "inventory.pricing.col.cm",
    defaultMessage: "Contribution margin",
    description: "Column",
  },
  colCmPct: { id: "inventory.pricing.col.cmPct", defaultMessage: "CM %", description: "Column" },
  colCmUnit: {
    id: "inventory.pricing.col.cmUnit",
    defaultMessage: "CM / unit",
    description: "Column",
  },
  notAvailable: {
    id: "inventory.pricing.notAvailable",
    defaultMessage: "n/a",
    description: "COGS of an item that carries no cost (service, untracked)",
  },
  notDefined: {
    id: "inventory.pricing.notDefined",
    defaultMessage: "—",
    description: "A figure that isn't defined (no revenue, no units)",
  },
  drillOpen: {
    id: "inventory.pricing.drillOpen",
    defaultMessage: "Show the items of {name}",
    description: "Button opening a category's SKUs",
  },
  drillClose: {
    id: "inventory.pricing.drillClose",
    defaultMessage: "Hide the items of {name}",
    description: "Button closing a category's SKUs",
  },
  totals: {
    id: "inventory.pricing.totals",
    defaultMessage:
      "Total · {units} units · Revenue {revenue} · COGS {cogs} · Gross profit {gp} ({gm}) · Variable costs {variable} · CM {cm} ({cmPct}) · CM / unit {cmUnit}",
    description: "Sticky totals bar",
  },
  definition: {
    id: "inventory.pricing.definition",
    defaultMessage:
      "Contribution margin = revenue − variable costs (COGS + other variable costs). Fixed costs are excluded.",
    description: "Definition under the pivot",
  },
  formulas: {
    id: "inventory.pricing.formulas",
    defaultMessage: "Formulas: {list}",
    description: "Formula versions used",
  },
  formulaRef: {
    id: "inventory.pricing.formulaRef",
    defaultMessage: "{key} v{version}{isDefault, select, true { (Numo9 default)} other {}}",
    description: "One formula version",
  },
  viewChart: { id: "inventory.pricing.viewChart", defaultMessage: "Chart", description: "View" },
  viewTable: { id: "inventory.pricing.viewTable", defaultMessage: "Table", description: "View" },
  waterfallTitle: {
    id: "inventory.pricing.waterfallTitle",
    defaultMessage: "From revenue to contribution margin",
    description: "Waterfall heading",
  },
  waterfallSummary: {
    id: "inventory.pricing.waterfallSummary",
    defaultMessage:
      "Revenue {revenue}, less COGS and variable costs, leaves a contribution margin of {cm}.",
    description: "Text summary of the waterfall for screen readers",
  },
  step_revenue: {
    id: "inventory.pricing.step.revenue",
    defaultMessage: "Revenue",
    description: "Waterfall step",
  },
  step_cogs: { id: "inventory.pricing.step.cogs", defaultMessage: "COGS", description: "Step" },
  step_gross_profit: {
    id: "inventory.pricing.step.grossProfit",
    defaultMessage: "Gross profit",
    description: "Waterfall step",
  },
  step_freight_out: {
    id: "inventory.pricing.step.freightOut",
    defaultMessage: "Freight-out",
    description: "Waterfall step: a variable cost kind",
  },
  step_commission: {
    id: "inventory.pricing.step.commission",
    defaultMessage: "Commissions",
    description: "Waterfall step",
  },
  step_payment_processing: {
    id: "inventory.pricing.step.paymentProcessing",
    defaultMessage: "Payment processing",
    description: "Waterfall step",
  },
  step_packaging: {
    id: "inventory.pricing.step.packaging",
    defaultMessage: "Packaging",
    description: "Waterfall step",
  },
  step_other: {
    id: "inventory.pricing.step.other",
    defaultMessage: "Other variable costs",
    description: "Waterfall step",
  },
  step_contribution_margin: {
    id: "inventory.pricing.step.contributionMargin",
    defaultMessage: "Contribution margin",
    description: "Waterfall step",
  },
  colStep: { id: "inventory.pricing.col.step", defaultMessage: "Step", description: "Column" },
  colAmount: {
    id: "inventory.pricing.col.amount",
    defaultMessage: "Amount",
    description: "Column",
  },
  colShare: {
    id: "inventory.pricing.col.share",
    defaultMessage: "Of revenue",
    description: "Column: % of revenue",
  },
  costLabel: {
    id: "inventory.pricing.costLabel",
    defaultMessage: "− {label}",
    description: "A cost step, written with a minus sign",
  },
  newScenario: {
    id: "inventory.pricing.newScenario",
    defaultMessage: "New scenario",
    description: "Button: a price scenario for the rows shown",
  },
  scenarios: {
    id: "inventory.pricing.scenarios",
    defaultMessage: "Price scenarios",
    description: "Link to the scenarios list",
  },
  emptyTitle: {
    id: "inventory.pricing.emptyTitle",
    defaultMessage: "No sales in this period",
    description: "Empty state",
  },
  emptyBody: {
    id: "inventory.pricing.emptyBody",
    defaultMessage: "Choose another period or grouping.",
    description: "Empty state",
  },
  failed: {
    id: "inventory.pricing.failed",
    defaultMessage: "Something went wrong. Try again.",
    description: "Generic failure",
  },
  retry: { id: "inventory.pricing.retry", defaultMessage: "Retry", description: "Button" },
  loading: { id: "inventory.pricing.loading", defaultMessage: "Loading…", description: "Status" },
  glyphOpen: {
    id: "inventory.pricing.glyphOpen",
    defaultMessage: "▾",
    description: "Open drill glyph (hidden from screen readers)",
  },
  glyphClosed: {
    id: "inventory.pricing.glyphClosed",
    defaultMessage: "▸",
    description: "Closed drill glyph (hidden from screen readers)",
  },
  percent: {
    id: "inventory.pricing.percent",
    defaultMessage: "{value} %",
    description: "A percentage",
  },
});
