import { defineMessages } from "@/i18n";

/** Stock adjustment and transfer editors and lists (H-04-T15). */
export const dm = defineMessages({
  adjustmentsTitle: {
    id: "inventory.document.adjustmentsTitle",
    defaultMessage: "Stock adjustments",
    description: "Heading of the adjustments list",
  },
  transfersTitle: {
    id: "inventory.document.transfersTitle",
    defaultMessage: "Stock transfers",
    description: "Heading of the transfers list",
  },
  newAdjustment: {
    id: "inventory.document.newAdjustment",
    defaultMessage: "New stock adjustment",
    description: "Button and heading",
  },
  newTransfer: {
    id: "inventory.document.newTransfer",
    defaultMessage: "New stock transfer",
    description: "Button and heading",
  },
  adjustmentTitle: {
    id: "inventory.document.adjustmentTitle",
    defaultMessage: "Adjustment {number}",
    description: "Heading of a posted adjustment",
  },
  transferTitle: {
    id: "inventory.document.transferTitle",
    defaultMessage: "Transfer {number}",
    description: "Heading of a posted transfer",
  },
  draftAdjustment: {
    id: "inventory.document.draftAdjustment",
    defaultMessage: "Draft stock adjustment",
    description: "Heading of a saved draft",
  },
  draftTransfer: {
    id: "inventory.document.draftTransfer",
    defaultMessage: "Draft stock transfer",
    description: "Heading of a saved draft",
  },
  statusDraft: {
    id: "inventory.document.statusDraft",
    defaultMessage: "Draft",
    description: "Status",
  },
  statusPosted: {
    id: "inventory.document.statusPosted",
    defaultMessage: "Posted",
    description: "Status",
  },
  statusReversed: {
    id: "inventory.document.statusReversed",
    defaultMessage: "Reversed",
    description: "Status",
  },
  date: { id: "inventory.document.date", defaultMessage: "Date", description: "Field" },
  reason: { id: "inventory.document.reason", defaultMessage: "Reason", description: "Field" },
  chooseReason: {
    id: "inventory.document.chooseReason",
    defaultMessage: "Choose a reason",
    description: "Empty option of the reason picker",
  },
  reasonOption: {
    id: "inventory.document.reasonOption",
    defaultMessage: "{reason} — posts to {account}",
    description: "Reason picker option with its account",
  },
  location: { id: "inventory.document.location", defaultMessage: "Location", description: "Field" },
  from: { id: "inventory.document.from", defaultMessage: "From", description: "Field" },
  to: { id: "inventory.document.to", defaultMessage: "To", description: "Field" },
  reference: {
    id: "inventory.document.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  notes: { id: "inventory.document.notes", defaultMessage: "Notes", description: "Field" },
  grid: {
    id: "inventory.document.grid",
    defaultMessage: "Stock lines",
    description: "Accessible name of the lines grid",
  },
  item: { id: "inventory.document.item", defaultMessage: "Item", description: "Column" },
  quantity: {
    id: "inventory.document.quantity",
    defaultMessage: "Qty (+ / −)",
    description: "Column of adjustments: signed quantity",
  },
  transferQty: {
    id: "inventory.document.transferQty",
    defaultMessage: "Qty",
    description: "Column of transfers",
  },
  unit: { id: "inventory.document.unit", defaultMessage: "Unit", description: "Column" },
  unitCost: {
    id: "inventory.document.unitCost",
    defaultMessage: "Unit cost (per base unit)",
    description: "Column",
  },
  baseQty: { id: "inventory.document.baseQty", defaultMessage: "Base qty", description: "Column" },
  onHand: {
    id: "inventory.document.onHand",
    defaultMessage: "On hand",
    description: "Column: on hand at the location",
  },
  pickItem: {
    id: "inventory.document.pickItem",
    defaultMessage: "Type an item, SKU or scan a barcode…",
    description: "Item picker placeholder",
  },
  tracked: { id: "inventory.document.tracked", defaultMessage: "Tracked", description: "Badge" },
  goods: { id: "inventory.document.goods", defaultMessage: "Goods", description: "Badge" },
  service: { id: "inventory.document.service", defaultMessage: "Service", description: "Badge" },
  defaultUnit: {
    id: "inventory.document.defaultUnit",
    defaultMessage: "Base unit",
    description: "Empty option of the unit picker",
  },
  saveDraft: {
    id: "inventory.document.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  post: { id: "inventory.document.post", defaultMessage: "Post", description: "Button" },
  cancel: { id: "inventory.document.cancel", defaultMessage: "Cancel", description: "Button" },
  reverse: { id: "inventory.document.reverse", defaultMessage: "Reverse", description: "Button" },
  reverseTitle: {
    id: "inventory.document.reverseTitle",
    defaultMessage: "Reverse {number}?",
    description: "Dialog heading",
  },
  reverseIntro: {
    id: "inventory.document.reverseIntro",
    defaultMessage:
      "Its movements are reversed at the same cost, with the reversal of its journal, on the date you choose.",
    description: "Dialog text",
  },
  reverseReason: {
    id: "inventory.document.reverseReason",
    defaultMessage: "Reason (required)",
    description: "Field",
  },
  saved: {
    id: "inventory.document.saved",
    defaultMessage: "Draft saved.",
    description: "Status",
  },
  posted: {
    id: "inventory.document.posted",
    defaultMessage: "{number} posted.",
    description: "Status",
  },
  reversed: {
    id: "inventory.document.reversed",
    defaultMessage: "{number} reversed.",
    description: "Status",
  },
  failed: {
    id: "inventory.document.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic error",
  },
  journal: {
    id: "inventory.document.journal",
    defaultMessage: "Journal {number}",
    description: "Link to the posted journal",
  },
  viewMovements: {
    id: "inventory.document.viewMovements",
    defaultMessage: "View movements",
    description: "Link",
  },
  value: {
    id: "inventory.document.value",
    defaultMessage: "Value {amount}",
    description: "Posted adjustment's value",
  },
  postedBy: {
    id: "inventory.document.postedBy",
    defaultMessage: "Posted by {name}",
    description: "Line under the heading",
  },
  reversalNote: {
    id: "inventory.document.reversalNote",
    defaultMessage: "Reversed on {date}: {reason}",
    description: "Line under the heading",
  },
  number: { id: "inventory.document.number", defaultMessage: "Number", description: "Column" },
  status: { id: "inventory.document.status", defaultMessage: "Status", description: "Column" },
  lines: { id: "inventory.document.lines", defaultMessage: "Lines", description: "Column" },
  open: {
    id: "inventory.document.open",
    defaultMessage: "Open {number}",
    description: "Link to a document",
  },
  none: {
    id: "inventory.document.none",
    defaultMessage: "Nothing here yet.",
    description: "Empty list",
  },
  draftNumber: {
    id: "inventory.document.draftNumber",
    defaultMessage: "Draft",
    description: "Number column of a draft",
  },
});
