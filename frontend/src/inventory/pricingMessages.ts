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
  glyphInfo: {
    id: "inventory.pricing.glyphInfo",
    defaultMessage: "ⓘ",
    description: "Explainer glyph (hidden from screen readers)",
  },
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

/** Price scenario editor (H-12-T12, wireframe H-12.3). */
export const pe = defineMessages({
  back: {
    id: "inventory.pricing.editor.back",
    defaultMessage: "Price scenarios",
    description: "Link back to the list",
  },
  name: {
    id: "inventory.pricing.editor.name",
    defaultMessage: "Scenario name",
    description: "Label",
  },
  estimate: {
    id: "inventory.pricing.editor.estimate",
    defaultMessage: "Estimate",
    description: "Badge: projections are estimates",
  },
  statusDraft: {
    id: "inventory.pricing.editor.statusDraft",
    defaultMessage: "Draft",
    description: "Scenario status",
  },
  statusApplied: {
    id: "inventory.pricing.editor.statusApplied",
    defaultMessage: "Applied",
    description: "Scenario status",
  },
  statusDiscarded: {
    id: "inventory.pricing.editor.statusDiscarded",
    defaultMessage: "Discarded",
    description: "Scenario status",
  },
  context: {
    id: "inventory.pricing.editor.context",
    defaultMessage:
      "Baseline {from} – {to} · current prices from {list} · {source, select, markdown {created from Movement & cover} other {created by hand}}",
    description: "Line under the heading",
  },
  noList: {
    id: "inventory.pricing.editor.noList",
    defaultMessage: "base prices",
    description: "No price list: the items' base prices",
  },
  appliedNote: {
    id: "inventory.pricing.editor.appliedNote",
    defaultMessage: "Applied to {list} from {date}. The scenario can no longer change.",
    description: "Read-only note of an applied scenario",
  },
  discardedNote: {
    id: "inventory.pricing.editor.discardedNote",
    defaultMessage: "Discarded: no price was changed.",
    description: "Read-only note of a discarded scenario",
  },
  changeSelected: {
    id: "inventory.pricing.editor.changeSelected",
    defaultMessage: "Change",
    description: "Bulk change group label",
  },
  changeType: {
    id: "inventory.pricing.editor.changeType",
    defaultMessage: "Change type",
    description: "Label",
  },
  changeValue: {
    id: "inventory.pricing.editor.changeValue",
    defaultMessage: "Value",
    description: "Label",
  },
  type_pct: {
    id: "inventory.pricing.editor.type.pct",
    defaultMessage: "+ / − %",
    description: "Change type",
  },
  type_amount: {
    id: "inventory.pricing.editor.type.amount",
    defaultMessage: "+ / − $",
    description: "Change type",
  },
  type_target_margin: {
    id: "inventory.pricing.editor.type.targetMargin",
    defaultMessage: "Target margin %",
    description: "Change type",
  },
  type_target_price: {
    id: "inventory.pricing.editor.type.targetPrice",
    defaultMessage: "Target price",
    description: "Change type",
  },
  elasticity: {
    id: "inventory.pricing.editor.elasticity",
    defaultMessage: "Elasticity",
    description: "Label",
  },
  rounding: {
    id: "inventory.pricing.editor.rounding",
    defaultMessage: "Rounding",
    description: "Label",
  },
  round_none: {
    id: "inventory.pricing.editor.round.none",
    defaultMessage: "To the cent",
    description: "Rounding rule",
  },
  round_99: {
    id: "inventory.pricing.editor.round.end99",
    defaultMessage: "End in .99",
    description: "Rounding rule",
  },
  round_95: {
    id: "inventory.pricing.editor.round.end95",
    defaultMessage: "End in .95",
    description: "Rounding rule",
  },
  round_05: {
    id: "inventory.pricing.editor.round.nickel",
    defaultMessage: "To the nickel (.05)",
    description: "Rounding rule",
  },
  round_whole: {
    id: "inventory.pricing.editor.round.whole",
    defaultMessage: "Whole dollar",
    description: "Rounding rule",
  },
  applySelected: {
    id: "inventory.pricing.editor.applySelected",
    defaultMessage:
      "{count, plural, =0 {Set on every line} one {Set on # line} other {Set on # lines}}",
    description: "Button: put the change on the selected lines (all when none is selected)",
  },
  explainElasticity: {
    id: "inventory.pricing.editor.explainElasticity",
    defaultMessage: "What is elasticity?",
    description: "Explainer button",
  },
  elasticityTitle: {
    id: "inventory.pricing.editor.elasticityTitle",
    defaultMessage: "Elasticity",
    description: "Explainer title",
  },
  elasticityBody: {
    id: "inventory.pricing.editor.elasticityBody",
    defaultMessage:
      "The % change in units sold for a 1 % change in price. −1.5 means a 10 % price cut sells about 15 % more units. 0 (the default) keeps units at the baseline. Units never go below 0. It is your estimate, not a forecast.",
    description: "Explainer text",
  },
  close: {
    id: "inventory.pricing.editor.close",
    defaultMessage: "Close",
    description: "Close button",
  },
  selectLine: {
    id: "inventory.pricing.editor.selectLine",
    defaultMessage: "Select {item}",
    description: "Row checkbox",
  },
  selectAll: {
    id: "inventory.pricing.editor.selectAll",
    defaultMessage: "Select every line",
    description: "Header checkbox",
  },
  colItem: {
    id: "inventory.pricing.editor.col.item",
    defaultMessage: "Item",
    description: "Column",
  },
  colChange: {
    id: "inventory.pricing.editor.col.change",
    defaultMessage: "Change",
    description: "Column",
  },
  colCurrent: {
    id: "inventory.pricing.editor.col.current",
    defaultMessage: "Current",
    description: "Column: current price",
  },
  colNew: {
    id: "inventory.pricing.editor.col.new",
    defaultMessage: "New price",
    description: "Column",
  },
  colDeltaPrice: {
    id: "inventory.pricing.editor.col.deltaPrice",
    defaultMessage: "Δ price",
    description: "Column",
  },
  colUnits: {
    id: "inventory.pricing.editor.col.units",
    defaultMessage: "Units base → projected",
    description: "Column",
  },
  colRevenue: {
    id: "inventory.pricing.editor.col.revenue",
    defaultMessage: "Revenue base → projected",
    description: "Column",
  },
  colVariable: {
    id: "inventory.pricing.editor.col.variable",
    defaultMessage: "Variable costs base → projected",
    description: "Column",
  },
  colCm: {
    id: "inventory.pricing.editor.col.cm",
    defaultMessage: "CM base → projected",
    description: "Column",
  },
  colDeltaCm: {
    id: "inventory.pricing.editor.col.deltaCm",
    defaultMessage: "Δ CM",
    description: "Column",
  },
  colChecks: {
    id: "inventory.pricing.editor.col.checks",
    defaultMessage: "Warnings",
    description: "Column: guard-rail warnings",
  },
  changeShown: {
    id: "inventory.pricing.editor.changeShown",
    defaultMessage: "{type} {value}",
    description: "A line's change, read-only",
  },
  arrow: {
    id: "inventory.pricing.editor.arrow",
    defaultMessage: "{before} → {after}",
    description: "Baseline → projected",
  },
  expectedUnits: {
    id: "inventory.pricing.editor.expectedUnits",
    defaultMessage: "Expected units for {item}",
    description: "Input for an item without baseline sales",
  },
  lineChangeType: {
    id: "inventory.pricing.editor.lineChangeType",
    defaultMessage: "Change type for {item}",
    description: "Per-line select",
  },
  lineChangeValue: {
    id: "inventory.pricing.editor.lineChangeValue",
    defaultMessage: "Change value for {item}",
    description: "Per-line input",
  },
  up: {
    id: "inventory.pricing.editor.up",
    defaultMessage: "up {value}",
    description: "Screen-reader word for a positive delta",
  },
  down: {
    id: "inventory.pricing.editor.down",
    defaultMessage: "down {value}",
    description: "Screen-reader word for a negative delta",
  },
  unchanged: {
    id: "inventory.pricing.editor.unchanged",
    defaultMessage: "unchanged",
    description: "Screen-reader word for a zero delta",
  },
  archived: {
    id: "inventory.pricing.editor.archived",
    defaultMessage: "Archived",
    description: "Badge",
  },
  noWarnings: {
    id: "inventory.pricing.editor.noWarnings",
    defaultMessage: "No warnings",
    description: "Checks column when clean",
  },
  totals: {
    id: "inventory.pricing.editor.totals",
    defaultMessage:
      "Totals (estimate) · Units {unitsBefore} → {unitsAfter} · Revenue {revenueBefore} → {revenueAfter} · CM {cmBefore} → {cmAfter} ({delta}{pct, select, none {} other {, {pct} %}}) · {warnings, plural, =0 {no warnings} one {# warning} other {# warnings}}",
    description: "Sticky totals bar",
  },
  save: {
    id: "inventory.pricing.editor.save",
    defaultMessage: "Save and project",
    description: "Button",
  },
  saved: {
    id: "inventory.pricing.editor.saved",
    defaultMessage: "Saved and projected again.",
    description: "Status",
  },
  project: {
    id: "inventory.pricing.editor.project",
    defaultMessage: "Project again",
    description: "Button: re-project on today's prices and costs",
  },
  discard: {
    id: "inventory.pricing.editor.discard",
    defaultMessage: "Discard",
    description: "Button",
  },
  discarded: {
    id: "inventory.pricing.editor.discarded",
    defaultMessage: "Scenario discarded. No price was changed.",
    description: "Status",
  },
  compare: {
    id: "inventory.pricing.editor.compare",
    defaultMessage: "Compare",
    description: "Link to the compare view",
  },
  projectedOn: {
    id: "inventory.pricing.editor.projectedOn",
    defaultMessage: "Projected on {date}",
    description: "When the projection was made",
  },
  loadError: {
    id: "inventory.pricing.editor.loadError",
    defaultMessage: "The scenario couldn't be loaded",
    description: "Error state",
  },
});

/** Price scenarios list (H-12-T12) and compare view (H-12-T13, wireframe H-12.4). */
export const pl = defineMessages({
  title: {
    id: "inventory.pricing.list.title",
    defaultMessage: "Price scenarios",
    description: "Page heading",
  },
  lead: {
    id: "inventory.pricing.list.lead",
    defaultMessage:
      "What-if price changes projected against actual sales. Nothing changes a price until a scenario is applied.",
    description: "Lead under the heading",
  },
  margins: {
    id: "inventory.pricing.list.margins",
    defaultMessage: "Margins & pricing",
    description: "Link to the margins screen",
  },
  colName: {
    id: "inventory.pricing.list.col.name",
    defaultMessage: "Scenario",
    description: "Column",
  },
  colStatus: {
    id: "inventory.pricing.list.col.status",
    defaultMessage: "Status",
    description: "Column",
  },
  colBaseline: {
    id: "inventory.pricing.list.col.baseline",
    defaultMessage: "Baseline",
    description: "Column",
  },
  colLines: {
    id: "inventory.pricing.list.col.lines",
    defaultMessage: "Items",
    description: "Column",
  },
  colDeltaCm: {
    id: "inventory.pricing.list.col.deltaCm",
    defaultMessage: "Δ CM (estimate)",
    description: "Column",
  },
  colWarnings: {
    id: "inventory.pricing.list.col.warnings",
    defaultMessage: "Warnings",
    description: "Column",
  },
  emptyTitle: {
    id: "inventory.pricing.list.emptyTitle",
    defaultMessage: "No price scenarios yet",
    description: "Empty state",
  },
  emptyBody: {
    id: "inventory.pricing.list.emptyBody",
    defaultMessage:
      "Start one from Margins & pricing, or with Create markdown scenario in Movement & cover.",
    description: "Empty state",
  },
  loadError: {
    id: "inventory.pricing.list.loadError",
    defaultMessage: "The scenarios couldn't be loaded",
    description: "Error state",
  },
});

/** Compare view (H-12-T13, wireframe H-12.4). */
export const pc = defineMessages({
  pickTwo: {
    id: "inventory.pricing.compare.pickTwo",
    defaultMessage: "Pick two or three scenarios in the list to compare them side by side.",
    description: "Compare page opened with fewer than two scenarios",
  },
  backToList: {
    id: "inventory.pricing.compare.backToList",
    defaultMessage: "Go to price scenarios",
    description: "Link from the empty compare page to the scenario list",
  },
  title: {
    id: "inventory.pricing.compare.title",
    defaultMessage: "Compare scenarios",
    description: "Page heading",
  },
  lead: {
    id: "inventory.pricing.compare.lead",
    defaultMessage: "Up to 3 scenarios side by side with their baseline.",
    description: "Lead under the heading",
  },
  select: {
    id: "inventory.pricing.compare.select",
    defaultMessage: "Compare {name}",
    description: "Checkbox of a scenario in the list",
  },
  selectHeader: {
    id: "inventory.pricing.compare.selectHeader",
    defaultMessage: "Compare",
    description: "Header of the selection column",
  },
  compareButton: {
    id: "inventory.pricing.compare.button",
    defaultMessage: "{count, plural, =0 {Compare} other {Compare (#)}}",
    description: "Button opening the compare view",
  },
  maxReached: {
    id: "inventory.pricing.compare.maxReached",
    defaultMessage: "You can compare at most 3 scenarios: clear one to choose another.",
    description: "Why the other checkboxes are disabled",
  },
  chooseTwo: {
    id: "inventory.pricing.compare.chooseTwo",
    defaultMessage: "Choose 2 or 3 scenarios to compare.",
    description: "Hint in the selection bar",
  },
  measure: {
    id: "inventory.pricing.compare.measure",
    defaultMessage: "Measure",
    description: "Column",
  },
  baseline: {
    id: "inventory.pricing.compare.baseline",
    defaultMessage: "Baseline",
    description: "Column",
  },
  units: { id: "inventory.pricing.compare.units", defaultMessage: "Units", description: "Row" },
  revenue: {
    id: "inventory.pricing.compare.revenue",
    defaultMessage: "Revenue",
    description: "Row",
  },
  cogs: { id: "inventory.pricing.compare.cogs", defaultMessage: "COGS", description: "Row" },
  variable: {
    id: "inventory.pricing.compare.variable",
    defaultMessage: "Variable costs",
    description: "Row",
  },
  cm: {
    id: "inventory.pricing.compare.cm",
    defaultMessage: "Contribution margin",
    description: "Row",
  },
  deltaCm: {
    id: "inventory.pricing.compare.deltaCm",
    defaultMessage: "Δ CM vs baseline",
    description: "Row",
  },
  cmPct: { id: "inventory.pricing.compare.cmPct", defaultMessage: "CM %", description: "Row" },
  checks: {
    id: "inventory.pricing.compare.checks",
    defaultMessage: "Warnings",
    description: "Row: warnings",
  },
  warnings: {
    id: "inventory.pricing.compare.warnings",
    defaultMessage: "{count, plural, =0 {none} one {# warning} other {# warnings}}",
    description: "Warnings of a scenario",
  },
  best: {
    id: "inventory.pricing.compare.best",
    defaultMessage: "Highest contribution margin",
    description: "Badge on the best scenario",
  },
  baselinesDiffer: {
    id: "inventory.pricing.compare.baselinesDiffer",
    defaultMessage:
      "The scenarios have different baseline periods: each Δ is against the scenario's own baseline; the Baseline column is the first scenario's.",
    description: "Note when baselines differ",
  },
  open: {
    id: "inventory.pricing.compare.open",
    defaultMessage: "Open {name}",
    description: "Link to a scenario",
  },
  apply: {
    id: "inventory.pricing.compare.apply",
    defaultMessage: "Apply {name}…",
    description: "Link to a scenario's apply step",
  },
  loadError: {
    id: "inventory.pricing.compare.loadError",
    defaultMessage: "The scenarios couldn't be compared",
    description: "Error state",
  },
});

/** Apply step (H-12-T13, wireframe H-12.5). */
export const pa = defineMessages({
  open: {
    id: "inventory.pricing.apply.open",
    defaultMessage: "Apply…",
    description: "Button opening the apply step",
  },
  title: {
    id: "inventory.pricing.apply.title",
    defaultMessage: "Apply scenario to a price list",
    description: "Dialog title",
  },
  description: {
    id: "inventory.pricing.apply.description",
    defaultMessage:
      "New prices start on the effective date; the prices in force end the day before. History is kept; nothing is overwritten.",
    description: "Dialog description",
  },
  priceList: {
    id: "inventory.pricing.apply.priceList",
    defaultMessage: "Price list",
    description: "Label",
  },
  effectiveFrom: {
    id: "inventory.pricing.apply.effectiveFrom",
    defaultMessage: "Effective from",
    description: "Label",
  },
  oldEnd: {
    id: "inventory.pricing.apply.oldEnd",
    defaultMessage: "Old prices end {date}.",
    description: "Hint under the date",
  },
  preview: {
    id: "inventory.pricing.apply.preview",
    defaultMessage: "Preview",
    description: "Button",
  },
  colItem: {
    id: "inventory.pricing.apply.col.item",
    defaultMessage: "Item",
    description: "Column",
  },
  colOld: {
    id: "inventory.pricing.apply.col.old",
    defaultMessage: "Price now",
    description: "Column",
  },
  colNew: {
    id: "inventory.pricing.apply.col.new",
    defaultMessage: "New price",
    description: "Column",
  },
  colFrom: {
    id: "inventory.pricing.apply.col.from",
    defaultMessage: "From",
    description: "Column",
  },
  colOldEnds: {
    id: "inventory.pricing.apply.col.oldEnds",
    defaultMessage: "Old price ends",
    description: "Column",
  },
  colResult: {
    id: "inventory.pricing.apply.col.result",
    defaultMessage: "Result",
    description: "Column",
  },
  noPrice: {
    id: "inventory.pricing.apply.noPrice",
    defaultMessage: "— (no price in this list)",
    description: "No current price",
  },
  out_will_change: {
    id: "inventory.pricing.apply.outcome.willChange",
    defaultMessage: "will change",
    description: "Preview outcome",
  },
  out_will_add: {
    id: "inventory.pricing.apply.outcome.willAdd",
    defaultMessage: "new price",
    description: "Preview outcome",
  },
  out_changed: {
    id: "inventory.pricing.apply.outcome.changed",
    defaultMessage: "changed",
    description: "Apply outcome",
  },
  out_new: {
    id: "inventory.pricing.apply.outcome.new",
    defaultMessage: "added",
    description: "Apply outcome",
  },
  out_skipped: {
    id: "inventory.pricing.apply.outcome.skipped",
    defaultMessage: "skipped",
    description: "Outcome",
  },
  out_failed: {
    id: "inventory.pricing.apply.outcome.failed",
    defaultMessage: "failed",
    description: "Outcome",
  },
  warned: {
    id: "inventory.pricing.apply.warned",
    defaultMessage:
      "{count, plural, one {# line has} other {# lines have}} guard-rail warnings. Applying is allowed; the warnings stay in the scenario.",
    description: "Warning banner before applying",
  },
  permission: {
    id: "inventory.pricing.apply.permission",
    defaultMessage: "Applying needs the permission “Apply price scenarios to price lists”.",
    description: "Permission note",
  },
  confirm: {
    id: "inventory.pricing.apply.confirm",
    defaultMessage:
      "{count, plural, =0 {Nothing to apply} one {Apply # price} other {Apply # prices}}",
    description: "Apply button with the number of prices that change",
  },
  cancel: { id: "inventory.pricing.apply.cancel", defaultMessage: "Cancel", description: "Button" },
  done: {
    id: "inventory.pricing.apply.done",
    defaultMessage:
      "Applied to {list} from {date}: {changed} changed, {added} added, {skipped} skipped, {failed} failed. The scenario is now applied.",
    description: "Result",
  },
  background: {
    id: "inventory.pricing.apply.background",
    defaultMessage: "Applying in the background: {done} of {total} lines…",
    description: "Progress of a large apply (a job)",
  },
  jobFailed: {
    id: "inventory.pricing.apply.jobFailed",
    defaultMessage:
      "The background apply stopped. Prices already changed stay; run it again to finish.",
    description: "A failed apply job",
  },
  audit: {
    id: "inventory.pricing.apply.audit",
    defaultMessage: "Open the audit log",
    description: "Link to the audit log of the apply",
  },
  close: {
    id: "inventory.pricing.apply.close",
    defaultMessage: "Close",
    description: "Close button",
  },
});
