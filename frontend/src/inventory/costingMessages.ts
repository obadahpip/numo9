import { defineMessages } from "@/i18n";

/** Costing settings card (H-05-T13), landed-cost dialog (H-05-T14), "Why this cost?" (T15). */
export const cm = defineMessages({
  settingsTitle: {
    id: "inventory.costing.settingsTitle",
    defaultMessage: "Inventory settings",
    description: "Heading of the inventory settings page",
  },
  cardTitle: {
    id: "inventory.costing.cardTitle",
    defaultMessage: "Costing",
    description: "Heading of the costing card",
  },
  cardIntro: {
    id: "inventory.costing.cardIntro",
    defaultMessage: "How Numo9 values stock and the cost of goods sold.",
    description: "Lead of the costing card",
  },
  method: { id: "inventory.costing.method", defaultMessage: "Method", description: "Field" },
  average: {
    id: "inventory.costing.average",
    defaultMessage: "Moving average (recommended)",
    description: "Costing method option",
  },
  averageHelp: {
    id: "inventory.costing.averageHelp",
    defaultMessage:
      "Each receipt updates the item's average: (on hand × average + received × cost) ÷ new on hand.",
    description: "Explanation of moving average",
  },
  fifo: {
    id: "inventory.costing.fifo",
    defaultMessage: "FIFO — first in, first out",
    description: "Costing method option",
  },
  fifoHelp: {
    id: "inventory.costing.fifoHelp",
    defaultMessage: "Sales use the oldest receipts' costs first; each receipt is a cost layer.",
    description: "Explanation of FIFO",
  },
  perLocation: {
    id: "inventory.costing.perLocation",
    defaultMessage: "Cost each location separately (location costing)",
    description: "Checkbox",
  },
  perLocationHelp: {
    id: "inventory.costing.perLocationHelp",
    defaultMessage:
      "Off: one cost per item across every location — transfers move quantity, not value.",
    description: "Help under the checkbox",
  },
  effectiveFrom: {
    id: "inventory.costing.effectiveFrom",
    defaultMessage: "Effective from",
    description: "Field",
  },
  effectiveHelp: {
    id: "inventory.costing.effectiveHelp",
    defaultMessage:
      "Only the first day of a fiscal year, and never a date that already has stock movements.",
    description: "Help under the date",
  },
  noStart: {
    id: "inventory.costing.noStart",
    defaultMessage: "No fiscal-year start is free of stock movements yet.",
    description: "When no date can be chosen",
  },
  inForce: {
    id: "inventory.costing.inForce",
    defaultMessage:
      "In force: {method}, {scope, select, location {per location} other {organisation-wide}}{since, select, none {} other {, since {since}}}.",
    description: "Summary of the costing in force",
  },
  scheduled: {
    id: "inventory.costing.scheduled",
    defaultMessage:
      "Scheduled: {method}, {scope, select, location {per location} other {organisation-wide}} from {date}.",
    description: "Summary of a scheduled change",
  },
  history: {
    id: "inventory.costing.history",
    defaultMessage: "Change history",
    description: "Heading of the history",
  },
  historyRow: {
    id: "inventory.costing.historyRow",
    defaultMessage:
      "{method}, {scope, select, location {per location} other {organisation-wide}} · {state, select, inForce {in force} other {scheduled}}{by, select, none {} other { · {by}}}",
    description: "One change in the history",
  },
  noHistory: {
    id: "inventory.costing.noHistory",
    defaultMessage: "Moving average, organisation-wide, since Inventory was activated.",
    description: "History without changes",
  },
  auditNote: {
    id: "inventory.costing.auditNote",
    defaultMessage: "Every change is in the audit log (scope Stock).",
    description: "Note under the history",
  },
  save: { id: "inventory.costing.save", defaultMessage: "Save", description: "Button" },
  cancel: { id: "inventory.costing.cancel", defaultMessage: "Cancel", description: "Button" },
  saved: {
    id: "inventory.costing.saved",
    defaultMessage: "Costing change saved.",
    description: "Status after saving",
  },
  loading: { id: "inventory.costing.loading", defaultMessage: "Loading…", description: "Status" },
  close: { id: "inventory.costing.close", defaultMessage: "Close", description: "Close button" },
  // ---- landed cost (T14) ----
  costLine: {
    id: "inventory.costing.costLine",
    defaultMessage: "{description} · {amount}",
    description: "A cost line of a bill that can be allocated",
  },
  allocate: {
    id: "inventory.costing.allocate",
    defaultMessage: "Allocate to receipts",
    description: "Bill line action",
  },
  landedTitle: {
    id: "inventory.costing.landedTitle",
    defaultMessage: "Allocate {amount} to receipts",
    description: "Landed-cost dialog title",
  },
  landedIntro: {
    id: "inventory.costing.landedIntro",
    defaultMessage: "The amount is added to the cost of the goods it brought in.",
    description: "Landed-cost dialog lead",
  },
  receipts: { id: "inventory.costing.receipts", defaultMessage: "Receipts", description: "Group" },
  searchReceipts: {
    id: "inventory.costing.searchReceipts",
    defaultMessage: "Search receipts by item",
    description: "Search box",
  },
  sameSupplier: {
    id: "inventory.costing.sameSupplier",
    defaultMessage: "Same supplier",
    description: "Badge on a receipt of the bill's supplier",
  },
  receiptLabel: {
    id: "inventory.costing.receiptLabel",
    defaultMessage: "{source} · {date} · {item} · {qty} {unit} · {value}",
    description: "A receipt in the picker",
  },
  basis: { id: "inventory.costing.basis", defaultMessage: "Basis", description: "Field" },
  byValue: { id: "inventory.costing.byValue", defaultMessage: "By value", description: "Basis" },
  byQuantity: {
    id: "inventory.costing.byQuantity",
    defaultMessage: "By quantity",
    description: "Basis",
  },
  byWeight: { id: "inventory.costing.byWeight", defaultMessage: "By weight", description: "Basis" },
  weightOf: {
    id: "inventory.costing.weightOf",
    defaultMessage: "Weight of {item} ({date})",
    description: "Weight input label",
  },
  preview: { id: "inventory.costing.preview", defaultMessage: "Preview", description: "Group" },
  previewRow: {
    id: "inventory.costing.previewRow",
    defaultMessage:
      "{item}: {amount} — on hand {onHand} → Inventory {toInventory}; sold → COGS {toCogs}",
    description: "One receipt in the preview",
  },
  previewTotal: {
    id: "inventory.costing.previewTotal",
    defaultMessage: "Total {amount}: Inventory {toInventory}, COGS {toCogs}",
    description: "Preview total",
  },
  pennyRule: {
    id: "inventory.costing.pennyRule",
    defaultMessage:
      "The penny remainder goes to the largest line: the allocation always equals the amount.",
    description: "Note under the preview",
  },
  apply: { id: "inventory.costing.apply", defaultMessage: "Apply", description: "Button" },
  applied: {
    id: "inventory.costing.applied",
    defaultMessage: "Landed cost posted ({journal}).",
    description: "Status after applying",
  },
  chooseReceipts: {
    id: "inventory.costing.chooseReceipts",
    defaultMessage: "Choose the receipts to see the split.",
    description: "Preview placeholder",
  },
  // ---- why this cost (T15) ----
  whyButton: {
    id: "inventory.costing.whyButton",
    defaultMessage: "Why this cost?",
    description: "Stock card row button",
  },
  whyTitle: {
    id: "inventory.costing.whyTitle",
    defaultMessage: "Why {cost}?",
    description: "Popover title",
  },
  whyScope: {
    id: "inventory.costing.whyScope",
    defaultMessage:
      "{method}, {scope, select, location {at {location}} other {organisation-wide}} · {basis}",
    description: "Popover subtitle",
  },
  before: {
    id: "inventory.costing.before",
    defaultMessage: "Before this movement",
    description: "Group",
  },
  beforeLine: {
    id: "inventory.costing.beforeLine",
    defaultMessage: "On hand {qty} · value {value}",
    description: "Quantity and value before",
  },
  averageLine: {
    id: "inventory.costing.averageLine",
    defaultMessage: "Average = {value} ÷ {qty} = {average}",
    description: "The average arithmetic",
  },
  thisMovement: {
    id: "inventory.costing.thisMovement",
    defaultMessage: "This movement",
    description: "Group",
  },
  movementLine: {
    id: "inventory.costing.movementLine",
    defaultMessage: "{qty} × {unit} = {total}",
    description: "Quantity × unit cost = total",
  },
  backordered: {
    id: "inventory.costing.backordered",
    defaultMessage:
      "{qty} issued beyond on hand at the last known cost (corrected by the next receipt).",
    description: "Back-order note",
  },
  layers: {
    id: "inventory.costing.layers",
    defaultMessage: "FIFO layers taken, oldest first",
    description: "Group",
  },
  layerLine: {
    id: "inventory.costing.layerLine",
    defaultMessage:
      "{opening, select, yes {Opening layer} other {Receipt of {date}}}: {qty} × {unit} = {value}",
    description: "One layer taken",
  },
  corrections: {
    id: "inventory.costing.corrections",
    defaultMessage: "Corrections",
    description: "Group",
  },
  correctionLine: {
    id: "inventory.costing.correctionLine",
    defaultMessage: "{date} · {amount} · {description}",
    description: "One correction",
  },
  effective: {
    id: "inventory.costing.effective",
    defaultMessage: "Effective cost {total} ({unit} each)",
    description: "Cost after corrections",
  },
  pending: {
    id: "inventory.costing.pending",
    defaultMessage: "A recalculation is still running: the cost will become {expected}.",
    description: "Recalculation job not finished",
  },
  source: {
    id: "inventory.costing.source",
    defaultMessage: "Figures from the costing API — the same numbers the ledger posted.",
    description: "Footnote",
  },
  correctionRow: {
    id: "inventory.costing.correctionRow",
    defaultMessage: "Cost correction",
    description: "Stock card type of a cost correction",
  },
  landedRow: {
    id: "inventory.costing.landedRow",
    defaultMessage: "Landed cost",
    description: "Stock card type of a landed-cost revaluation",
  },
});
