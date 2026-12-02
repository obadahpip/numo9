import { defineMessages } from "@/i18n";

/** The item's Analytics tab (H-09-T10). */
export const aim = defineMessages({
  tab: {
    id: "inventory.itemAnalytics.tab",
    defaultMessage: "Analytics",
    description: "Item tab: the item's ranks and trend",
  },
  rankRevenue: {
    id: "inventory.itemAnalytics.rankRevenue",
    defaultMessage: "Rank by revenue",
    description: "Tile",
  },
  rankQty: {
    id: "inventory.itemAnalytics.rankQty",
    defaultMessage: "Rank by quantity",
    description: "Tile",
  },
  rankMargin: {
    id: "inventory.itemAnalytics.rankMargin",
    defaultMessage: "Rank by margin",
    description: "Tile",
  },
  rankOf: {
    id: "inventory.itemAnalytics.rankOf",
    defaultMessage: "#{rank} of {of}",
    description: "The item's rank among the items sold",
  },
  notRanked: {
    id: "inventory.itemAnalytics.notRanked",
    defaultMessage: "Not sold",
    description: "Tile: no sales in the last 90 days",
  },
  last90: {
    id: "inventory.itemAnalytics.last90",
    defaultMessage: "Last 90 days ({from} – {to}) · class {abc}",
    description: "Under the tiles: the window and the ABC class",
  },
  last90NoClass: {
    id: "inventory.itemAnalytics.last90NoClass",
    defaultMessage: "Last 90 days ({from} – {to})",
    description: "Under the tiles: the window",
  },
  trendTitle: {
    id: "inventory.itemAnalytics.trendTitle",
    defaultMessage: "Revenue per month, last 12 months",
    description: "Sparkline heading",
  },
  trendLast: {
    id: "inventory.itemAnalytics.trendLast",
    defaultMessage: "{month}: {amount}",
    description: "The last month's revenue next to the sparkline",
  },
  showTable: {
    id: "inventory.itemAnalytics.showTable",
    defaultMessage: "Show as table",
    description: "Toggle: the sparkline's table",
  },
  showChart: {
    id: "inventory.itemAnalytics.showChart",
    defaultMessage: "Show as chart",
    description: "Toggle: back to the sparkline",
  },
  month: { id: "inventory.itemAnalytics.month", defaultMessage: "Month", description: "Column" },
  noSales: {
    id: "inventory.itemAnalytics.noSales",
    defaultMessage: "This item hasn't been sold in the last 12 months.",
    description: "Empty state of the tab",
  },
  openBestSellers: {
    id: "inventory.itemAnalytics.openBestSellers",
    defaultMessage: "Open best sellers",
    description: "Link to the best-sellers screen",
  },
  loadError: {
    id: "inventory.itemAnalytics.loadError",
    defaultMessage: "The item's analytics couldn't be loaded.",
    description: "Error on the Analytics tab",
  },
});
