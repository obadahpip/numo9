import { defineMessages } from "@/i18n";

/** The management KPI dashboard (H-13-T09, wireframes H-13.1 … H-13.4). */
export const km = defineMessages({
  title: {
    id: "kpis.dashboard.title",
    defaultMessage: "Management KPIs",
    description: "Heading of the KPI dashboard",
  },
  intro: {
    id: "kpis.dashboard.intro",
    defaultMessage:
      "Each tile shows the KPI for the period, the change against the compare period and its status against your threshold.",
    description: "Reading help under the heading",
  },
  period: {
    id: "kpis.dashboard.period",
    defaultMessage: "Period",
    description: "Label of the period select",
  },
  preset: {
    id: "kpis.dashboard.preset",
    defaultMessage:
      "{preset, select, this_month {This month} last_month {Last month} this_quarter {This quarter} last_quarter {Last quarter} ytd {Year to date} last_90_days {Last 90 days} last_12_months {Last 12 months} custom {Custom dates} other {Period}}",
    description: "Period preset option",
  },
  from: { id: "kpis.dashboard.from", defaultMessage: "From", description: "Custom period start" },
  to: { id: "kpis.dashboard.to", defaultMessage: "To", description: "Custom period end" },
  compare: {
    id: "kpis.dashboard.compare",
    defaultMessage: "Compare with",
    description: "Label of the compare select",
  },
  compareMode: {
    id: "kpis.dashboard.compareMode",
    defaultMessage:
      "{mode, select, previous {Previous period} prior_year {Same period last year} none {No comparison} other {Comparison}}",
    description: "Compare option",
  },
  group: { id: "kpis.dashboard.group", defaultMessage: "Group", description: "KPI group select" },
  asOf: {
    id: "kpis.dashboard.asOf",
    defaultMessage: "Figures as of {time}",
    description: "When the figures were computed",
  },
  periodLine: {
    id: "kpis.dashboard.periodLine",
    defaultMessage: "{from} – {to}",
    description: "A period's dates",
  },
  periodValue: {
    id: "kpis.dashboard.periodValue",
    defaultMessage: "{period}: {value}",
    description: "A KPI's value for a period, in the details",
  },
  costAccounts: {
    id: "kpis.dashboard.costAccounts",
    defaultMessage: "Cost accounts",
    description: "Button opening the fixed / variable cost-account mapping",
  },
  exportPdf: { id: "kpis.dashboard.exportPdf", defaultMessage: "PDF", description: "Export link" },
  exportXlsx: {
    id: "kpis.dashboard.exportXlsx",
    defaultMessage: "XLSX",
    description: "Export link",
  },
  exportLabel: {
    id: "kpis.dashboard.exportLabel",
    defaultMessage: "Export the KPIs as {format}",
    description: "Accessible name of an export link",
  },
  close: { id: "kpis.dashboard.close", defaultMessage: "Close", description: "Close a panel" },
  unavailable: {
    id: "kpis.dashboard.unavailable",
    defaultMessage: "The KPIs couldn't be loaded.",
    description: "Error when the grid can't be read",
  },
  retry: { id: "kpis.dashboard.retry", defaultMessage: "Try again", description: "Retry" },
  empty: {
    id: "kpis.dashboard.empty",
    defaultMessage: "This group has no KPIs yet.",
    description: "A group without KPI definitions",
  },
  na: { id: "kpis.dashboard.na", defaultMessage: "n/a", description: "Not available value" },
  value: {
    id: "kpis.dashboard.value",
    defaultMessage:
      "{unit, select, percent {{value} %} ratio {{value} ×} days {{value} days} other {{value}}}",
    description: "A KPI value with its unit (percent, ratio, days; units and currency as given)",
  },
  change: {
    id: "kpis.dashboard.change",
    defaultMessage:
      "{direction, select, up {▲ {change}} down {▼ {change}} other {No change}} vs {compare}",
    description: "Change against the compare period, with the compare value",
  },
  points: {
    id: "kpis.dashboard.points",
    defaultMessage: "{value} pts",
    description: "A change of a percentage KPI, in percentage points",
  },
  compareNa: {
    id: "kpis.dashboard.compareNa",
    defaultMessage: "Compare period: n/a — {reason}",
    description: "The compare period has no value: the reason",
  },
  status: {
    id: "kpis.dashboard.status",
    defaultMessage:
      "{status, select, on_target {On target} watch {Watch} alert {Alert} other {}}: {direction, select, higher_better {target {target}, alert {alert} or below} other {target {target}, alert {alert} or above}}",
    description: "Threshold chip: the status in words with the target and alert level",
  },
  defaultFormula: {
    id: "kpis.dashboard.defaultFormula",
    defaultMessage: "Default formula",
    description: "Badge: the Numo9 default formula applies until the client's formula is approved",
  },
  mapCosts: {
    id: "kpis.dashboard.mapCosts",
    defaultMessage: "Map cost accounts",
    description: "Action of an n/a tile: open the cost-account mapping",
  },
  open: {
    id: "kpis.dashboard.open",
    defaultMessage: "{name}: details",
    description: "Accessible name of the button opening a KPI's details",
  },
  trendLabel: {
    id: "kpis.dashboard.trendLabel",
    defaultMessage: "Trend of {name}",
    description: "Accessible name of the trend chart",
  },
  formula: { id: "kpis.dashboard.formula", defaultMessage: "Formula", description: "Heading" },
  formulaVersion: {
    id: "kpis.dashboard.formulaVersion",
    defaultMessage: "{key} · version {version} · {source}",
    description: "The formula's key, version and source note",
  },
  thisPeriod: {
    id: "kpis.dashboard.thisPeriod",
    defaultMessage: "This period",
    description: "Column heading",
  },
  comparePeriod: {
    id: "kpis.dashboard.comparePeriod",
    defaultMessage: "Compare",
    description: "Column heading",
  },
  inputs: { id: "kpis.dashboard.inputs", defaultMessage: "Inputs", description: "Heading" },
  symbol: { id: "kpis.dashboard.symbol", defaultMessage: "Symbol", description: "Column heading" },
  source: {
    id: "kpis.dashboard.source",
    defaultMessage: "Data source",
    description: "Column heading",
  },
  trend: { id: "kpis.dashboard.trend", defaultMessage: "Trend", description: "Heading" },
  periodColumn: {
    id: "kpis.dashboard.periodColumn",
    defaultMessage: "Period",
    description: "Column heading of the trend table",
  },
  valueColumn: {
    id: "kpis.dashboard.valueColumn",
    defaultMessage: "Value",
    description: "Column heading of the trend table",
  },
  threshold: {
    id: "kpis.dashboard.threshold",
    defaultMessage: "Threshold",
    description: "Heading",
  },
  directionHelp: {
    id: "kpis.dashboard.directionHelp",
    defaultMessage:
      "{direction, select, higher_better {Higher is better: on target at or above the target, alert at or below the alert level.} other {Lower is better: on target at or below the target, alert at or above the alert level.}}",
    description: "How the threshold colours a KPI",
  },
  target: { id: "kpis.dashboard.target", defaultMessage: "Target", description: "Field label" },
  alert: { id: "kpis.dashboard.alert", defaultMessage: "Alert level", description: "Field label" },
  saveThreshold: {
    id: "kpis.dashboard.saveThreshold",
    defaultMessage: "Save threshold",
    description: "Button",
  },
  removeThreshold: {
    id: "kpis.dashboard.removeThreshold",
    defaultMessage: "Remove threshold",
    description: "Button",
  },
  thresholdSaved: {
    id: "kpis.dashboard.thresholdSaved",
    defaultMessage: "Threshold saved.",
    description: "Status after saving a threshold",
  },
  thresholdRemoved: {
    id: "kpis.dashboard.thresholdRemoved",
    defaultMessage: "Threshold removed.",
    description: "Status after removing a threshold",
  },
  noThreshold: {
    id: "kpis.dashboard.noThreshold",
    defaultMessage: "No threshold set.",
    description: "Read-only threshold section without a threshold",
  },
  thresholdReadOnly: {
    id: "kpis.dashboard.thresholdReadOnly",
    defaultMessage: "Target {target}, alert level {alert}.",
    description: "Read-only threshold",
  },
  exportDetail: {
    id: "kpis.dashboard.exportDetail",
    defaultMessage: "Export detail (XLSX)",
    description: "Link exporting one KPI's detail",
  },
  sparkline: {
    id: "kpis.dashboard.sparkline",
    defaultMessage: "Last {count} periods",
    description: "Hidden description of a tile's sparkline (values are in the details)",
  },
});
