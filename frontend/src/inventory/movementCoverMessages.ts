import { defineMessages } from "@/i18n";

/** Movement & cover (H-10-T08, wireframes H-10.1 … H-10.3). */
export const mc = defineMessages({
  title: {
    id: "inventory.movementCover.title",
    defaultMessage: "Movement & cover",
    description: "Page heading: stock movement analysis",
  },
  lead: {
    id: "inventory.movementCover.lead",
    defaultMessage:
      "How fast stock sells at each location, how long it lasts, and what is slow or dead.",
    description: "Lead under the heading",
  },
  snapshot: {
    id: "inventory.movementCover.snapshot",
    defaultMessage: "Stock snapshot as of {date}",
    description: "Date of the last daily stock snapshot the figures read",
  },
  noSnapshot: {
    id: "inventory.movementCover.noSnapshot",
    defaultMessage: "No stock snapshot yet",
    description: "Shown before the first daily snapshot",
  },
  exportCsv: {
    id: "inventory.movementCover.exportCsv",
    defaultMessage: "Export CSV",
    description: "Download the rows as CSV",
  },
  exportXlsx: {
    id: "inventory.movementCover.exportXlsx",
    defaultMessage: "Export XLSX",
    description: "Download the rows as an Excel workbook",
  },
  windowLabel: {
    id: "inventory.movementCover.windowLabel",
    defaultMessage: "Window",
    description: "Accessible name of the window control",
  },
  windowDays: {
    id: "inventory.movementCover.windowDays",
    defaultMessage: "{days} d",
    description: "Window option: a number of days, abbreviated",
  },
  windowDaysLong: {
    id: "inventory.movementCover.windowDaysLong",
    defaultMessage: "{days} days",
    description: "A number of days, in full",
  },
  excludeStockouts: {
    id: "inventory.movementCover.excludeStockouts",
    defaultMessage: "Exclude stock-out days",
    description: "Checkbox: leave days without stock out of the velocity",
  },
  location: {
    id: "inventory.movementCover.location",
    defaultMessage: "Location",
    description: "Location filter label",
  },
  allLocations: {
    id: "inventory.movementCover.allLocations",
    defaultMessage: "All locations",
    description: "Location filter: no filter",
  },
  search: {
    id: "inventory.movementCover.search",
    defaultMessage: "Search item code or name",
    description: "Placeholder and label of the search box",
  },
  classFilter: {
    id: "inventory.movementCover.classFilter",
    defaultMessage: "Class",
    description: "Accessible name of the class filter chips",
  },
  classAll: {
    id: "inventory.movementCover.classAll",
    defaultMessage: "All {count}",
    description: "Class filter chip: every row, with the count",
  },
  classCount: {
    id: "inventory.movementCover.classCount",
    defaultMessage: "{label} {count}",
    description: "Class filter chip: class name and count",
  },
  onlyInsufficient: {
    id: "inventory.movementCover.onlyInsufficient",
    defaultMessage: "Only insufficient history ({count})",
    description: "Checkbox: only pairs with less history than the window",
  },
  fast: {
    id: "inventory.movementCover.class.fast",
    defaultMessage: "Fast",
    description: "Movement class",
  },
  normal: {
    id: "inventory.movementCover.class.normal",
    defaultMessage: "Normal",
    description: "Movement class",
  },
  slow: {
    id: "inventory.movementCover.class.slow",
    defaultMessage: "Slow",
    description: "Movement class",
  },
  dead: {
    id: "inventory.movementCover.class.dead",
    defaultMessage: "Dead",
    description: "Movement class",
  },
  classChip: {
    id: "inventory.movementCover.classChip",
    defaultMessage: "Class: {label}",
    description: "Accessible name of a class chip",
  },
  select: {
    id: "inventory.movementCover.select",
    defaultMessage: "Select",
    description: "Header of the selection column",
  },
  selectAll: {
    id: "inventory.movementCover.selectAll",
    defaultMessage: "Select every row on this page",
    description: "Select-all checkbox",
  },
  selectRow: {
    id: "inventory.movementCover.selectRow",
    defaultMessage: "Select {item} at {location}",
    description: "Row checkbox",
  },
  item: {
    id: "inventory.movementCover.col.item",
    defaultMessage: "Item",
    description: "Column",
  },
  locationCol: {
    id: "inventory.movementCover.col.location",
    defaultMessage: "Location",
    description: "Column",
  },
  onHand: {
    id: "inventory.movementCover.col.onHand",
    defaultMessage: "On hand",
    description: "Column: quantity on hand",
  },
  velocity: {
    id: "inventory.movementCover.col.velocity",
    defaultMessage: "Velocity/day",
    description: "Column: average units sold per day",
  },
  sigma: {
    id: "inventory.movementCover.col.sigma",
    defaultMessage: "σ",
    description: "Column: standard deviation of daily sales",
  },
  cover: {
    id: "inventory.movementCover.col.cover",
    defaultMessage: "Cover",
    description: "Column: days of cover",
  },
  lastSale: {
    id: "inventory.movementCover.col.lastSale",
    defaultMessage: "Last sale",
    description: "Column",
  },
  lastReceipt: {
    id: "inventory.movementCover.col.lastReceipt",
    defaultMessage: "Last receipt",
    description: "Column",
  },
  sellThrough: {
    id: "inventory.movementCover.col.sellThrough",
    defaultMessage: "Sell-through",
    description: "Column: sell-through %",
  },
  turnover: {
    id: "inventory.movementCover.col.turnover",
    defaultMessage: "Turnover",
    description: "Column: inventory turnover",
  },
  dio: {
    id: "inventory.movementCover.col.dio",
    defaultMessage: "DIO",
    description: "Column: days inventory outstanding",
  },
  classCol: {
    id: "inventory.movementCover.col.class",
    defaultMessage: "Class",
    description: "Column",
  },
  actions: {
    id: "inventory.movementCover.col.actions",
    defaultMessage: "Actions",
    description: "Column of the row menu",
  },
  sortBy: {
    id: "inventory.movementCover.sortBy",
    defaultMessage: "Sort by {column}",
    description: "Accessible name of a sortable column header",
  },
  explain: {
    id: "inventory.movementCover.explain",
    defaultMessage: "What is {metric}?",
    description: "Accessible name of the ⓘ explainer button",
  },
  coverDays: {
    id: "inventory.movementCover.coverDays",
    defaultMessage: "{days} d",
    description: "Cover chip: days of cover",
  },
  coverDaysLabel: {
    id: "inventory.movementCover.coverDaysLabel",
    defaultMessage: "Cover {days} days",
    description: "Accessible name of a cover chip",
  },
  noRecentSales: {
    id: "inventory.movementCover.noRecentSales",
    defaultMessage: "No recent sales",
    description: "Cover chip when nothing sold in the window",
  },
  outOfStock: {
    id: "inventory.movementCover.outOfStock",
    defaultMessage: "Out of stock",
    description: "Cover chip when nothing is on hand",
  },
  backOrder: {
    id: "inventory.movementCover.backOrder",
    defaultMessage: "Back-order {qty}",
    description: "Cover chip for a negative on hand",
  },
  newBadge: {
    id: "inventory.movementCover.newBadge",
    defaultMessage: "New: {days, plural, one {# day} other {# days}} of history",
    description: "Badge: less history than the window",
  },
  stockoutBadge: {
    id: "inventory.movementCover.stockoutBadge",
    defaultMessage: "{days, plural, one {# stock-out day} other {# stock-out days}} excluded",
    description: "Badge: stock-out days left out of the velocity",
  },
  backOrderBadge: {
    id: "inventory.movementCover.backOrderBadge",
    defaultMessage: "Back-order",
    description: "Badge: negative on hand",
  },
  notDefined: {
    id: "inventory.movementCover.notDefined",
    defaultMessage: "—",
    description: "A figure that is not defined (e.g. DIO without COGS)",
  },
  percent: {
    id: "inventory.movementCover.percent",
    defaultMessage: "{value} %",
    description: "A percentage",
  },
  never: {
    id: "inventory.movementCover.never",
    defaultMessage: "Never",
    description: "No sale or receipt yet",
  },
  rowsSummary: {
    id: "inventory.movementCover.rowsSummary",
    defaultMessage: "{from}–{to} of {total} rows",
    description: "Paging summary",
  },
  previous: {
    id: "inventory.movementCover.previous",
    defaultMessage: "Previous",
    description: "Previous page",
  },
  next: {
    id: "inventory.movementCover.next",
    defaultMessage: "Next",
    description: "Next page",
  },
  rowMenu: {
    id: "inventory.movementCover.rowMenu",
    defaultMessage: "Actions for {item} at {location}",
    description: "Accessible name of a row's ⋯ menu",
  },
  openItem: {
    id: "inventory.movementCover.openItem",
    defaultMessage: "Open item",
    description: "Row menu",
  },
  stockCard: {
    id: "inventory.movementCover.stockCard",
    defaultMessage: "Stock card and movements",
    description: "Row menu",
  },
  writeDown: {
    id: "inventory.movementCover.writeDown",
    defaultMessage: "Create write-down draft",
    description: "Action: draft a write-down stock adjustment",
  },
  markdown: {
    id: "inventory.movementCover.markdown",
    defaultMessage: "Create markdown scenario",
    description: "Action: start a markdown price scenario",
  },
  markdownUnavailable: {
    id: "inventory.movementCover.markdownUnavailable",
    defaultMessage: "Markdown scenarios arrive with price scenarios: not available yet.",
    description: "Why the markdown action is disabled",
  },
  whyClass: {
    id: "inventory.movementCover.whyClass",
    defaultMessage: "Why this class?",
    description: "Row menu: explain the class",
  },
  selected: {
    id: "inventory.movementCover.selected",
    defaultMessage: "{count, plural, one {# selected} other {# selected}}",
    description: "Bulk bar: number of selected rows",
  },
  clearSelection: {
    id: "inventory.movementCover.clearSelection",
    defaultMessage: "Clear selection",
    description: "Bulk bar",
  },
  bulkLabel: {
    id: "inventory.movementCover.bulkLabel",
    defaultMessage: "Actions on the selected rows",
    description: "Accessible name of the bulk bar",
  },
  dialogTitle: {
    id: "inventory.movementCover.dialogTitle",
    defaultMessage: "Create write-down adjustment draft",
    description: "Write-down dialog title",
  },
  dialogLead: {
    id: "inventory.movementCover.dialogLead",
    defaultMessage:
      "One draft stock adjustment per location, reason Write-down. Nothing posts until you review and post the draft.",
    description: "Write-down dialog description",
  },
  date: {
    id: "inventory.movementCover.date",
    defaultMessage: "Date",
    description: "Field label",
  },
  reference: {
    id: "inventory.movementCover.reference",
    defaultMessage: "Reference",
    description: "Field label",
  },
  referenceDefault: {
    id: "inventory.movementCover.referenceDefault",
    defaultMessage: "Dead stock review {date}",
    description: "Default reference of the write-down",
  },
  quantityChoice: {
    id: "inventory.movementCover.quantityChoice",
    defaultMessage: "Quantity",
    description: "Label of the quantity choice",
  },
  wholeOnHand: {
    id: "inventory.movementCover.wholeOnHand",
    defaultMessage: "Whole quantity on hand",
    description: "Quantity choice",
  },
  typed: {
    id: "inventory.movementCover.typed",
    defaultMessage: "Enter quantities per line",
    description: "Quantity choice",
  },
  qtyFor: {
    id: "inventory.movementCover.qtyFor",
    defaultMessage: "Quantity to write down for {item}",
    description: "Accessible name of a line quantity",
  },
  draftFor: {
    id: "inventory.movementCover.draftFor",
    defaultMessage: "{location} — draft {n}",
    description: "Group heading in the write-down dialog",
  },
  estimated: {
    id: "inventory.movementCover.estimated",
    defaultMessage: "Estimated value written down",
    description: "Total of the write-down dialog",
  },
  estimatedNote: {
    id: "inventory.movementCover.estimatedNote",
    defaultMessage: "Value at today's average cost; the posted adjustment uses the costing method.",
    description: "Note under the estimated value",
  },
  nothingToWriteDown: {
    id: "inventory.movementCover.nothingToWriteDown",
    defaultMessage: "None of the selected rows has stock on hand.",
    description: "Write-down dialog when nothing can be written down",
  },
  cancel: {
    id: "inventory.movementCover.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  createDrafts: {
    id: "inventory.movementCover.createDrafts",
    defaultMessage: "Create drafts",
    description: "Button: create the write-down drafts",
  },
  draftsCreated: {
    id: "inventory.movementCover.draftsCreated",
    defaultMessage:
      "{count, plural, one {# draft adjustment created (not posted).} other {# draft adjustments created (not posted).}}",
    description: "Result of the write-down",
  },
  openDraft: {
    id: "inventory.movementCover.openDraft",
    defaultMessage: "Open draft {location}",
    description: "Link to a created draft",
  },
  failed: {
    id: "inventory.movementCover.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic failure",
  },
  close: {
    id: "inventory.movementCover.close",
    defaultMessage: "Close",
    description: "Close button",
  },
  loadError: {
    id: "inventory.movementCover.loadError",
    defaultMessage: "The movement figures couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "inventory.movementCover.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  emptyTitle: {
    id: "inventory.movementCover.emptyTitle",
    defaultMessage: "No stock to analyse",
    description: "Empty state: no tracked stock or sales",
  },
  emptyBody: {
    id: "inventory.movementCover.emptyBody",
    defaultMessage: "Tracked items with stock on hand or sales in the window appear here.",
    description: "Empty state body",
  },
  emptyClassTitle: {
    id: "inventory.movementCover.emptyClassTitle",
    defaultMessage: "No {label} stock at these thresholds.",
    description: "Empty state of a class filter",
  },
  emptyClassBody: {
    id: "inventory.movementCover.emptyClassBody",
    defaultMessage: "Change the thresholds in Inventory settings, or show every class.",
    description: "Empty state of a class filter",
  },
  showAll: {
    id: "inventory.movementCover.showAll",
    defaultMessage: "Show all classes",
    description: "Button of the class empty state",
  },
  glossary: {
    id: "inventory.movementCover.glossary",
    defaultMessage:
      "Full definitions: the metric glossary of the Numo9 documentation (Analytics › Metric definitions › Stock-movement analysis).",
    description: "Where the full definitions are",
  },
  exVelocityTitle: {
    id: "inventory.movementCover.exTitle.velocity",
    defaultMessage: "Velocity",
    description: "Explainer title",
  },
  exVelocity: {
    id: "inventory.movementCover.ex.velocity",
    defaultMessage:
      "Average units sold per day over the window, net of returns. With stock-out days excluded, days without stock and without a sale don't count.",
    description: "Explainer",
  },
  exSigmaTitle: {
    id: "inventory.movementCover.exTitle.sigma",
    defaultMessage: "Standard deviation (σ)",
    description: "Explainer title",
  },
  exSigma: {
    id: "inventory.movementCover.ex.sigma",
    defaultMessage:
      "How much daily sales vary around the velocity (sample standard deviation; days without a sale count as 0).",
    description: "Explainer",
  },
  exCoverTitle: {
    id: "inventory.movementCover.exTitle.cover",
    defaultMessage: "Days of cover",
    description: "Explainer title",
  },
  exCover: {
    id: "inventory.movementCover.ex.cover",
    defaultMessage:
      "On hand ÷ velocity: how many days the stock lasts at the current pace. Green: {fast} days or less · Amber: up to {slow} · Red: over {slow} days or no recent sales.",
    description: "Explainer",
  },
  exSellThroughTitle: {
    id: "inventory.movementCover.exTitle.sellThrough",
    defaultMessage: "Sell-through",
    description: "Explainer title",
  },
  exSellThrough: {
    id: "inventory.movementCover.ex.sellThrough",
    defaultMessage: "Sold ÷ (on hand at the start of the window + received in it).",
    description: "Explainer",
  },
  exTurnoverTitle: {
    id: "inventory.movementCover.exTitle.turnover",
    defaultMessage: "Inventory turnover",
    description: "Explainer title",
  },
  exTurnover: {
    id: "inventory.movementCover.ex.turnover",
    defaultMessage:
      "Cost of goods sold in the window ÷ average inventory value (from the daily stock snapshots). Not annualised.",
    description: "Explainer",
  },
  exDioTitle: {
    id: "inventory.movementCover.exTitle.dio",
    defaultMessage: "Days inventory outstanding (DIO)",
    description: "Explainer title",
  },
  exDio: {
    id: "inventory.movementCover.ex.dio",
    defaultMessage:
      "Average inventory value ÷ cost of goods sold × days: how many days of cost the stock represents.",
    description: "Explainer",
  },
  exStockoutsTitle: {
    id: "inventory.movementCover.exTitle.stockouts",
    defaultMessage: "Stock-out days",
    description: "Explainer title",
  },
  exStockouts: {
    id: "inventory.movementCover.ex.stockouts",
    defaultMessage:
      "Days whose closing stock is 0 or less and with no sale. Excluding them keeps a sold-out item's velocity from looking slow.",
    description: "Explainer",
  },
  exWindowTitle: {
    id: "inventory.movementCover.exTitle.window",
    defaultMessage: "Choosing the window",
    description: "Explainer title",
  },
  exWindow: {
    id: "inventory.movementCover.ex.window",
    defaultMessage:
      "A short window follows recent demand; a long one smooths seasons. Seasonal items read best over 365 days.",
    description: "Explainer",
  },
  reasonDead: {
    id: "inventory.movementCover.reason.dead",
    defaultMessage: "No sale for {days} days while stock is on hand (Dead: {limit} days or more).",
    description: "Why this class",
  },
  reasonSlowNoSales: {
    id: "inventory.movementCover.reason.slowNoSales",
    defaultMessage: "Stock on hand and no sales in the window (Slow).",
    description: "Why this class",
  },
  reasonSlowCover: {
    id: "inventory.movementCover.reason.slowCover",
    defaultMessage: "Cover above {limit} days (Slow).",
    description: "Why this class",
  },
  reasonFast: {
    id: "inventory.movementCover.reason.fast",
    defaultMessage: "Selling with cover of {limit} days or less (Fast).",
    description: "Why this class",
  },
  reasonNormal: {
    id: "inventory.movementCover.reason.normal",
    defaultMessage:
      "Selling, with cover between the Fast and Slow thresholds, or nothing to judge (Normal).",
    description: "Why this class",
  },
  cardLine: {
    id: "inventory.movementCover.cardLine",
    defaultMessage: "{velocity}/day · on hand {onHand} · last sale {date}",
    description: "Mobile card line",
  },
  openMarkdown: {
    id: "inventory.movementCover.openMarkdown",
    defaultMessage: "Markdown scenario created (a draft: no price changed). Open it",
    description: "Link to the draft price scenario the markdown action created (H-12-T09)",
  },
  glyphInfo: {
    id: "inventory.movementCover.glyphInfo",
    defaultMessage: "ⓘ",
    description: "Explainer glyph (hidden from screen readers)",
  },
  glyphMenu: {
    id: "inventory.movementCover.glyphMenu",
    defaultMessage: "⋯",
    description: "Row menu glyph (hidden from screen readers)",
  },
  sortAsc: {
    id: "inventory.movementCover.sortAsc",
    defaultMessage: "▲",
    description: "Ascending sort glyph (hidden from screen readers)",
  },
  sortDesc: {
    id: "inventory.movementCover.sortDesc",
    defaultMessage: "▼",
    description: "Descending sort glyph (hidden from screen readers)",
  },
  writeOff: {
    id: "inventory.movementCover.writeOff",
    defaultMessage: "−{qty}",
    description: "Quantity written off (negative)",
  },
  whyTitle: {
    id: "inventory.movementCover.whyTitle",
    defaultMessage: "{item} — {label}",
    description: "Title of the Why this class? dialog",
  },
});
