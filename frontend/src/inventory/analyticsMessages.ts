import { defineMessages } from "@/i18n";

/** Best sellers (H-09-T09, wireframes H-09.1 … H-09.3). */
export const am = defineMessages({
  title: {
    id: "inventory.analytics.title",
    defaultMessage: "Best sellers",
    description: "Page heading: the best-selling items",
  },
  lead: {
    id: "inventory.analytics.lead",
    defaultMessage: "Which products sell most, bring in the most revenue and make the most margin.",
    description: "Lead under the heading",
  },
  metricLabel: {
    id: "inventory.analytics.metricLabel",
    defaultMessage: "Rank by",
    description: "Accessible name of the metric control",
  },
  metricQty: {
    id: "inventory.analytics.metric.qty",
    defaultMessage: "Quantity",
    description: "Metric: quantity sold in the base unit",
  },
  metricRevenue: {
    id: "inventory.analytics.metric.revenue",
    defaultMessage: "Revenue",
    description: "Metric: net revenue before tax",
  },
  metricMargin: {
    id: "inventory.analytics.metric.margin",
    defaultMessage: "Margin $",
    description: "Metric: gross margin in dollars",
  },
  metricMarginPct: {
    id: "inventory.analytics.metric.marginPct",
    defaultMessage: "Margin %",
    description: "Metric: gross margin as a percentage of revenue",
  },
  period: {
    id: "inventory.analytics.period",
    defaultMessage: "Period",
    description: "Label of the period picker",
  },
  presetThisMonth: {
    id: "inventory.analytics.preset.thisMonth",
    defaultMessage: "This month",
    description: "Period preset",
  },
  presetLastMonth: {
    id: "inventory.analytics.preset.lastMonth",
    defaultMessage: "Last month",
    description: "Period preset",
  },
  presetThisQuarter: {
    id: "inventory.analytics.preset.thisQuarter",
    defaultMessage: "This quarter",
    description: "Period preset",
  },
  presetLastQuarter: {
    id: "inventory.analytics.preset.lastQuarter",
    defaultMessage: "Last quarter",
    description: "Period preset",
  },
  presetYtd: {
    id: "inventory.analytics.preset.ytd",
    defaultMessage: "Year to date",
    description: "Period preset: fiscal year to date",
  },
  presetLast90: {
    id: "inventory.analytics.preset.last90",
    defaultMessage: "Last 90 days",
    description: "Period preset",
  },
  presetLast12: {
    id: "inventory.analytics.preset.last12",
    defaultMessage: "Last 12 months",
    description: "Period preset",
  },
  presetCustom: {
    id: "inventory.analytics.preset.custom",
    defaultMessage: "Custom range",
    description: "Period preset: choose the dates",
  },
  from: { id: "inventory.analytics.from", defaultMessage: "From", description: "Date field" },
  to: { id: "inventory.analytics.to", defaultMessage: "To", description: "Date field" },
  periodRange: {
    id: "inventory.analytics.periodRange",
    defaultMessage: "{from} – {to}",
    description: "A period: first and last day",
  },
  compared: {
    id: "inventory.analytics.compared",
    defaultMessage: "Rank change compared with {from} – {to}",
    description: "Under the chart title: the comparison period",
  },
  itemType: {
    id: "inventory.analytics.itemType",
    defaultMessage: "Item type",
    description: "Filter label",
  },
  allTypes: {
    id: "inventory.analytics.allTypes",
    defaultMessage: "All item types",
    description: "Filter option: no item-type filter",
  },
  typeTracked: {
    id: "inventory.analytics.type.tracked",
    defaultMessage: "Tracked stock",
    description: "Item type",
  },
  typeUntracked: {
    id: "inventory.analytics.type.untracked",
    defaultMessage: "Untracked goods",
    description: "Item type",
  },
  typeService: {
    id: "inventory.analytics.type.service",
    defaultMessage: "Service",
    description: "Item type",
  },
  show: {
    id: "inventory.analytics.show",
    defaultMessage: "Show",
    description: "Label: top/bottom N",
  },
  top: {
    id: "inventory.analytics.top",
    defaultMessage: "Top {count}",
    description: "Option: the best N items",
  },
  bottom: {
    id: "inventory.analytics.bottom",
    defaultMessage: "Bottom {count}",
    description: "Option: the worst N items",
  },
  viewChart: {
    id: "inventory.analytics.viewChart",
    defaultMessage: "Chart",
    description: "View toggle: bar chart",
  },
  viewTable: {
    id: "inventory.analytics.viewTable",
    defaultMessage: "Table",
    description: "View toggle: data table (the chart's accessible alternative)",
  },
  viewLabel: {
    id: "inventory.analytics.viewLabel",
    defaultMessage: "View",
    description: "Accessible name of the chart / table toggle",
  },
  asOf: {
    id: "inventory.analytics.asOf",
    defaultMessage: "As of {time}",
    description: "Freshness stamp: when the figures were last rebuilt",
  },
  notBuilt: {
    id: "inventory.analytics.notBuilt",
    defaultMessage: "Not rebuilt yet — figures follow each document as it posts",
    description: "Freshness stamp before the first full rebuild",
  },
  refresh: { id: "inventory.analytics.refresh", defaultMessage: "Refresh", description: "Button" },
  refreshing: {
    id: "inventory.analytics.refreshing",
    defaultMessage: "Refreshing…",
    description: "Button while the snapshot is rebuilt",
  },
  queued: {
    id: "inventory.analytics.queued",
    defaultMessage: "Refreshing in the background — follow it in the job tray.",
    description: "Status: a big organisation's rebuild runs as a job",
  },
  chartTitle: {
    id: "inventory.analytics.chartTitle",
    defaultMessage: "{metric} by item, {direction}",
    description: "Chart and table title: metric and top/bottom N",
  },
  chartLabel: {
    id: "inventory.analytics.chartLabel",
    defaultMessage: "{metric} by item, {from} – {to}",
    description: "Accessible name of the bar chart",
  },
  barTooltip: {
    id: "inventory.analytics.barTooltip",
    defaultMessage: "Rank {rank} · {value}",
    description: "Tooltip of a bar: rank and value",
  },
  rank: { id: "inventory.analytics.rank", defaultMessage: "Rank", description: "Column" },
  change: { id: "inventory.analytics.change", defaultMessage: "Change", description: "Column" },
  item: { id: "inventory.analytics.item", defaultMessage: "Item", description: "Column" },
  qty: { id: "inventory.analytics.qty", defaultMessage: "Quantity", description: "Column" },
  revenue: { id: "inventory.analytics.revenue", defaultMessage: "Revenue", description: "Column" },
  cogs: {
    id: "inventory.analytics.cogs",
    defaultMessage: "COGS",
    description: "Column: cost of goods sold",
  },
  margin: { id: "inventory.analytics.margin", defaultMessage: "Margin", description: "Column" },
  marginPct: {
    id: "inventory.analytics.marginPct",
    defaultMessage: "Margin %",
    description: "Column",
  },
  abc: { id: "inventory.analytics.abc", defaultMessage: "ABC", description: "Column: ABC class" },
  notApplicable: {
    id: "inventory.analytics.notApplicable",
    defaultMessage: "n/a",
    description: "Margin of an item without cost (service, untracked goods)",
  },
  notApplicableHelp: {
    id: "inventory.analytics.notApplicableHelp",
    defaultMessage: "Services and untracked goods have no cost: their margin is n/a.",
    description: "Note under the table",
  },
  up: {
    id: "inventory.analytics.up",
    defaultMessage: "Up {count}",
    description: "Rank movement: moved up N places (screen readers)",
  },
  down: {
    id: "inventory.analytics.down",
    defaultMessage: "Down {count}",
    description: "Rank movement: moved down N places (screen readers)",
  },
  same: {
    id: "inventory.analytics.same",
    defaultMessage: "Same rank",
    description: "Rank movement: unchanged",
  },
  new: {
    id: "inventory.analytics.new",
    defaultMessage: "new",
    description: "Rank movement: not sold in the comparison period",
  },
  abcClass: {
    id: "inventory.analytics.abcClass",
    defaultMessage: "Class {letter}",
    description: "Accessible name of an ABC chip",
  },
  abcTitle: {
    id: "inventory.analytics.abcTitle",
    defaultMessage: "ABC classes (by revenue share)",
    description: "Heading of the ABC summary",
  },
  abcLine: {
    id: "inventory.analytics.abcLine",
    defaultMessage:
      "Up to {threshold} % of revenue — {items, plural, one {# item} other {# items}}",
    description: "ABC summary line: threshold and item count",
  },
  abcShare: {
    id: "inventory.analytics.abcShare",
    defaultMessage: "{revenue} · {share} %",
    description: "ABC summary: revenue and share",
  },
  abcThresholds: {
    id: "inventory.analytics.abcThresholds",
    defaultMessage: "Thresholds {a} / {b} / {c}",
    description: "The ABC thresholds in %",
  },
  total: {
    id: "inventory.analytics.total",
    defaultMessage: "Total ({count, plural, one {# item} other {# items}})",
    description: "Totals row of every ranked item",
  },
  emptyTitle: {
    id: "inventory.analytics.emptyTitle",
    defaultMessage: "No sales in this period",
    description: "Empty state heading",
  },
  emptyBody: {
    id: "inventory.analytics.emptyBody",
    defaultMessage: "Choose another period, or clear the filters.",
    description: "Empty state text",
  },
  emptyAction: {
    id: "inventory.analytics.emptyAction",
    defaultMessage: "Show the last 12 months",
    description: "Empty state button",
  },
  loadError: {
    id: "inventory.analytics.loadError",
    defaultMessage: "The best sellers couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "inventory.analytics.retry", defaultMessage: "Try again", description: "Button" },
  exportCsv: {
    id: "inventory.analytics.exportCsv",
    defaultMessage: "Export CSV",
    description: "Link: the lines behind the rows shown",
  },
  exportXlsx: {
    id: "inventory.analytics.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Link: the lines behind the rows shown",
  },
  drill: {
    id: "inventory.analytics.drill",
    defaultMessage: "Show the lines of {item}",
    description: "Accessible name of a row's drill button",
  },
  drawerTitle: {
    id: "inventory.analytics.drawerTitle",
    defaultMessage: "{item} — lines",
    description: "Drill drawer heading",
  },
  drawerSummary: {
    id: "inventory.analytics.drawerSummary",
    defaultMessage:
      "{from} – {to} · {count, plural, one {# line} other {# lines}} · quantity {qty} · revenue {revenue}",
    description: "Drill drawer: period, line count and totals",
  },
  drawerNote: {
    id: "inventory.analytics.drawerNote",
    defaultMessage:
      "Only an invoice's current revision counts; credit notes reduce quantity and revenue on their own date.",
    description: "Drill drawer note",
  },
  date: { id: "inventory.analytics.date", defaultMessage: "Date", description: "Column" },
  document: {
    id: "inventory.analytics.document",
    defaultMessage: "Document",
    description: "Column",
  },
  customer: {
    id: "inventory.analytics.customer",
    defaultMessage: "Customer",
    description: "Column",
  },
  close: { id: "inventory.analytics.close", defaultMessage: "Close", description: "Button" },
  category: {
    id: "inventory.analytics.category",
    defaultMessage: "Category",
    description: "Filter label",
  },
  allCategories: {
    id: "inventory.analytics.allCategories",
    defaultMessage: "All categories",
    description: "Filter option: no category filter",
  },
  location: {
    id: "inventory.analytics.location",
    defaultMessage: "Location",
    description: "Filter label",
  },
  allLocations: {
    id: "inventory.analytics.allLocations",
    defaultMessage: "All locations",
    description: "Filter option: no location filter",
  },
  allCustomers: {
    id: "inventory.analytics.allCustomers",
    defaultMessage: "All customers",
    description: "Filter option: no customer filter",
  },
  priceList: {
    id: "inventory.analytics.priceList",
    defaultMessage: "Price list",
    description: "Filter label: the customer's price list",
  },
  allPriceLists: {
    id: "inventory.analytics.allPriceLists",
    defaultMessage: "All price lists",
    description: "Filter option: no price-list filter",
  },
  filters: {
    id: "inventory.analytics.filters",
    defaultMessage: "Filters",
    description: "Accessible name of the filter row",
  },
  glyphSame: {
    id: "inventory.analytics.glyphSame",
    defaultMessage: "=",
    description: "Rank movement glyph: unchanged (decorative; the text is for screen readers)",
  },
  glyphUp: {
    id: "inventory.analytics.glyphUp",
    defaultMessage: "▲{count}",
    description: "Rank movement glyph: up N places",
  },
  glyphDown: {
    id: "inventory.analytics.glyphDown",
    defaultMessage: "▼{count}",
    description: "Rank movement glyph: down N places",
  },
  titleWithPeriod: {
    id: "inventory.analytics.titleWithPeriod",
    defaultMessage: "{title} · {period}",
    description: "Chart heading: title and period",
  },
  percent: {
    id: "inventory.analytics.percent",
    defaultMessage: "{value} %",
    description: "A percentage (margin %)",
  },
});
