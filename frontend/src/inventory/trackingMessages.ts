import { defineMessages } from "@/i18n";

/**
 * Batch / serial tracking (H-06-T11, T12): the line-grid picker, expiry chips, the item's
 * Batches/Serials tab, the traceability report and the batch settings card.
 */
export const tm = defineMessages({
  column: {
    id: "inventory.tracking.column",
    defaultMessage: "Batches / serials",
    description: "Line grid column header",
  },
  notTracked: {
    id: "inventory.tracking.notTracked",
    defaultMessage: "—",
    description: "Picker cell of an item not tracked by batch or serial",
  },
  serialSummary: {
    id: "inventory.tracking.serialSummary",
    defaultMessage: "{count, plural, one {# serial} other {# serials}}",
    description: "Picker cell when the serial count matches the quantity",
  },
  batchSummary: {
    id: "inventory.tracking.batchSummary",
    defaultMessage: "{count, plural, one {# batch} other {# batches}}",
    description: "Picker cell when the batch quantities match the line quantity",
  },
  pickSerials: {
    id: "inventory.tracking.pickSerials",
    defaultMessage: "Pick serials ({given} of {needed})",
    description: "Picker cell when serials are missing",
  },
  pickBatches: {
    id: "inventory.tracking.pickBatches",
    defaultMessage: "Pick batches ({given} of {needed})",
    description: "Picker cell when batch quantities are missing",
  },
  openHint: {
    id: "inventory.tracking.openHint",
    defaultMessage: "{label} — Ctrl+B",
    description: "Accessible name of the picker button with its shortcut",
  },
  serialTitle: {
    id: "inventory.tracking.serialTitle",
    defaultMessage: "Serial numbers — {item}",
    description: "Picker dialog title (serial item)",
  },
  batchTitle: {
    id: "inventory.tracking.batchTitle",
    defaultMessage: "Batches — {item}",
    description: "Picker dialog title (batch item)",
  },
  count: {
    id: "inventory.tracking.count",
    defaultMessage: "{given} of {needed}",
    description: "Running count of serials or batch quantity against the line quantity",
  },
  serialIntro: {
    id: "inventory.tracking.serialIntro",
    defaultMessage:
      "One serial number per unit. Paste many, generate a range or scan; the count must equal the line quantity.",
    description: "Serial dialog description",
  },
  batchIntroIn: {
    id: "inventory.tracking.batchIntroIn",
    defaultMessage:
      "Name the batch of what comes in: a new batch number with its manufacture and expiry dates, or an existing one.",
    description: "Batch dialog description on a receipt",
  },
  batchIntroOut: {
    id: "inventory.tracking.batchIntroOut",
    defaultMessage:
      "Choose the batches to take from. Suggest picks the earliest expiry first and skips expired batches.",
    description: "Batch dialog description on an issue",
  },
  paste: {
    id: "inventory.tracking.paste",
    defaultMessage: "Paste many (one per line, or separated by commas, tabs or spaces)",
    description: "Label of the paste-many box",
  },
  addPasted: {
    id: "inventory.tracking.addPasted",
    defaultMessage: "Add",
    description: "Adds the pasted serial numbers",
  },
  range: { id: "inventory.tracking.range", defaultMessage: "Range", description: "Group label" },
  prefix: { id: "inventory.tracking.prefix", defaultMessage: "Prefix", description: "Field" },
  from: { id: "inventory.tracking.from", defaultMessage: "From", description: "Field" },
  to: { id: "inventory.tracking.to", defaultMessage: "To", description: "Field" },
  digits: { id: "inventory.tracking.digits", defaultMessage: "Digits", description: "Field" },
  addRange: {
    id: "inventory.tracking.addRange",
    defaultMessage: "Add range",
    description: "Button: generate SN-001 … SN-100",
  },
  rangeTooBig: {
    id: "inventory.tracking.rangeTooBig",
    defaultMessage: "Give a range of at most {max} numbers, from a number to a larger one.",
    description: "Range generator error",
  },
  scan: { id: "inventory.tracking.scan", defaultMessage: "Scan", description: "Button" },
  stopScan: {
    id: "inventory.tracking.stopScan",
    defaultMessage: "Stop scanning",
    description: "Button",
  },
  camera: {
    id: "inventory.tracking.camera",
    defaultMessage: "Camera preview",
    description: "Accessible name of the scanner video",
  },
  noCamera: {
    id: "inventory.tracking.noCamera",
    defaultMessage: "The camera isn't available: type or paste the serial numbers instead.",
    description: "Scanner error",
  },
  duplicates: {
    id: "inventory.tracking.duplicates",
    defaultMessage: "Already in the list, not added again: {numbers}",
    description: "Note after pasting serials that were already there",
  },
  remove: {
    id: "inventory.tracking.remove",
    defaultMessage: "Remove {number}",
    description: "Accessible name of a chip's remove button",
  },
  clear: {
    id: "inventory.tracking.clear",
    defaultMessage: "Clear all",
    description: "Removes every serial number",
  },
  chosen: {
    id: "inventory.tracking.chosen",
    defaultMessage: "Chosen serial numbers",
    description: "List label",
  },
  suggest: {
    id: "inventory.tracking.suggest",
    defaultMessage: "Suggest (first expiry first)",
    description: "Button: FEFO suggestion",
  },
  shortfall: {
    id: "inventory.tracking.shortfall",
    defaultMessage: "Unexpired batches at this location hold {short} less than needed.",
    description: "Suggestion note",
  },
  expiredSkipped: {
    id: "inventory.tracking.expiredSkipped",
    defaultMessage: "Expired, skipped by the suggestion: {numbers}",
    description: "Suggestion note",
  },
  expiredPolicyBlock: {
    id: "inventory.tracking.expiredPolicyBlock",
    defaultMessage: "Your organisation doesn't issue expired batches.",
    description: "Suggestion note under the block setting",
  },
  expiredPolicyWarn: {
    id: "inventory.tracking.expiredPolicyWarn",
    defaultMessage: "Issuing an expired batch is allowed with a warning.",
    description: "Suggestion note under the warn setting",
  },
  batchNumber: {
    id: "inventory.tracking.batchNumber",
    defaultMessage: "Batch",
    description: "Column / field",
  },
  batchQty: {
    id: "inventory.tracking.batchQty",
    defaultMessage: "Quantity",
    description: "Column",
  },
  available: {
    id: "inventory.tracking.available",
    defaultMessage: "Available",
    description: "Column: quantity of the batch at the location",
  },
  mfgDate: { id: "inventory.tracking.mfgDate", defaultMessage: "Made", description: "Column" },
  expiryDate: {
    id: "inventory.tracking.expiryDate",
    defaultMessage: "Expiry",
    description: "Column",
  },
  addBatch: {
    id: "inventory.tracking.addBatch",
    defaultMessage: "Add batch",
    description: "Adds a batch row",
  },
  removeBatch: {
    id: "inventory.tracking.removeBatch",
    defaultMessage: "Remove batch row {row}",
    description: "Accessible name",
  },
  cellLabel: {
    id: "inventory.tracking.cellLabel",
    defaultMessage: "{column}, row {row}",
    description: "Accessible name of a batch row field",
  },
  done: { id: "inventory.tracking.done", defaultMessage: "Done", description: "Button" },
  cancel: { id: "inventory.tracking.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "inventory.tracking.close", defaultMessage: "Close", description: "Button" },
  // ---- expiry chips -----------------------------------------------------------------------
  chipExpired: {
    id: "inventory.tracking.chipExpired",
    defaultMessage: "Expired {date}",
    description: "Red expiry chip",
  },
  chipSoon: {
    id: "inventory.tracking.chipSoon",
    defaultMessage: "{date} · {days, plural, one {# day} other {# days}}",
    description: "Amber expiry chip: date and days left",
  },
  chipNone: {
    id: "inventory.tracking.chipNone",
    defaultMessage: "No expiry",
    description: "Batch without an expiry date",
  },
  // ---- item tab ----------------------------------------------------------------------------
  tab: {
    id: "inventory.tracking.tab",
    defaultMessage: "Batches/Serials",
    description: "Item tab",
  },
  tabTitleBatches: {
    id: "inventory.tracking.tabTitleBatches",
    defaultMessage: "Batches",
    description: "Heading of the item tab (batch item)",
  },
  tabTitleSerials: {
    id: "inventory.tracking.tabTitleSerials",
    defaultMessage: "Serial numbers",
    description: "Heading of the item tab (serial item)",
  },
  inStockOnly: {
    id: "inventory.tracking.inStockOnly",
    defaultMessage: "In stock only",
    description: "Filter checkbox",
  },
  location: {
    id: "inventory.tracking.location",
    defaultMessage: "Location",
    description: "Column",
  },
  onHand: { id: "inventory.tracking.onHand", defaultMessage: "On hand", description: "Column" },
  serialNumber: {
    id: "inventory.tracking.serialNumber",
    defaultMessage: "Serial number",
    description: "Column",
  },
  status: { id: "inventory.tracking.status", defaultMessage: "Status", description: "Column" },
  lastMoved: {
    id: "inventory.tracking.lastMoved",
    defaultMessage: "Last moved",
    description: "Column",
  },
  statusInStock: {
    id: "inventory.tracking.statusInStock",
    defaultMessage: "In stock",
    description: "Serial status",
  },
  statusIssued: {
    id: "inventory.tracking.statusIssued",
    defaultMessage: "Issued",
    description: "Serial status",
  },
  statusScrapped: {
    id: "inventory.tracking.statusScrapped",
    defaultMessage: "Scrapped",
    description: "Serial status",
  },
  traceLink: {
    id: "inventory.tracking.traceLink",
    defaultMessage: "Trace {number}",
    description: "Link to the traceability report",
  },
  emptyBatches: {
    id: "inventory.tracking.emptyBatches",
    defaultMessage: "No batches yet: they are created by the receipts that name them.",
    description: "Empty state",
  },
  emptySerials: {
    id: "inventory.tracking.emptySerials",
    defaultMessage: "No serial numbers yet: they are created by the receipts that name them.",
    description: "Empty state",
  },
  notTrackedItem: {
    id: "inventory.tracking.notTrackedItem",
    defaultMessage:
      "This item isn't tracked by batch or serial number. Choose the tracking on its Details tab.",
    description: "Item tab for an item without tracking",
  },
  loadFailed: {
    id: "inventory.tracking.loadFailed",
    defaultMessage: "This couldn't be loaded. Try again.",
    description: "Error",
  },
  // ---- tracking mode on the item -----------------------------------------------------------
  modeLabel: {
    id: "inventory.tracking.modeLabel",
    defaultMessage: "Tracking",
    description: "Item field",
  },
  modeNone: {
    id: "inventory.tracking.modeNone",
    defaultMessage: "None — quantities only",
    description: "Tracking option",
  },
  modeBatch: {
    id: "inventory.tracking.modeBatch",
    defaultMessage: "Batch / lot — number, manufacture and expiry dates",
    description: "Tracking option",
  },
  modeSerial: {
    id: "inventory.tracking.modeSerial",
    defaultMessage: "Serial number — one per unit",
    description: "Tracking option",
  },
  // ---- traceability report -----------------------------------------------------------------
  traceTitle: {
    id: "inventory.tracking.traceTitle",
    defaultMessage: "Traceability",
    description: "Page heading",
  },
  traceIntro: {
    id: "inventory.tracking.traceIntro",
    defaultMessage:
      "Where a batch or serial number came from, and where it went: receipts and suppliers, documents and customers.",
    description: "Page intro",
  },
  find: { id: "inventory.tracking.find", defaultMessage: "Find", description: "Field group" },
  kindBatch: { id: "inventory.tracking.kindBatch", defaultMessage: "Batch", description: "Option" },
  kindSerial: {
    id: "inventory.tracking.kindSerial",
    defaultMessage: "Serial number",
    description: "Option",
  },
  kindLabel: {
    id: "inventory.tracking.kindLabel",
    defaultMessage: "Look for",
    description: "Select label",
  },
  searchLabel: {
    id: "inventory.tracking.searchLabel",
    defaultMessage: "Number or item code",
    description: "Search field",
  },
  searchButton: {
    id: "inventory.tracking.searchButton",
    defaultMessage: "Search",
    description: "Button",
  },
  matches: {
    id: "inventory.tracking.matches",
    defaultMessage: "Matches",
    description: "Search results label",
  },
  match: {
    id: "inventory.tracking.match",
    defaultMessage: "{number} · {code} {name}",
    description: "Search result",
  },
  noMatch: {
    id: "inventory.tracking.noMatch",
    defaultMessage: "Nothing found for “{q}”.",
    description: "Empty search",
  },
  batchHeading: {
    id: "inventory.tracking.batchHeading",
    defaultMessage: "Batch {number} — {code} {name}",
    description: "Trace heading",
  },
  serialHeading: {
    id: "inventory.tracking.serialHeading",
    defaultMessage: "Serial {number} — {code} {name}",
    description: "Trace heading",
  },
  batchFacts: {
    id: "inventory.tracking.batchFacts",
    defaultMessage: "Made {made} · received {received} · on hand {onHand}",
    description: "Trace header facts",
  },
  levelsLine: {
    id: "inventory.tracking.levelsLine",
    defaultMessage: "{location}: {qty}",
    description: "Quantity at a location",
  },
  serialAt: {
    id: "inventory.tracking.serialAt",
    defaultMessage: "{status} · {location}",
    description: "Serial status and location",
  },
  backward: {
    id: "inventory.tracking.backward",
    defaultMessage: "Where it came from",
    description: "Section heading (backward trace)",
  },
  forward: {
    id: "inventory.tracking.forward",
    defaultMessage: "Where it went",
    description: "Section heading (forward trace)",
  },
  chain: {
    id: "inventory.tracking.chain",
    defaultMessage: "Every movement",
    description: "Section heading (serial chain)",
  },
  customers: {
    id: "inventory.tracking.customers",
    defaultMessage: "Customers (recall list)",
    description: "Section heading",
  },
  suppliers: {
    id: "inventory.tracking.suppliers",
    defaultMessage: "Suppliers",
    description: "Section heading",
  },
  colDate: { id: "inventory.tracking.colDate", defaultMessage: "Date", description: "Column" },
  colDocument: {
    id: "inventory.tracking.colDocument",
    defaultMessage: "Document",
    description: "Column",
  },
  colWho: {
    id: "inventory.tracking.colWho",
    defaultMessage: "Contact or destination",
    description: "Column",
  },
  colQty: { id: "inventory.tracking.colQty", defaultMessage: "Quantity", description: "Column" },
  transferTo: {
    id: "inventory.tracking.transferTo",
    defaultMessage: "{from} → {to}",
    description: "Transfer row",
  },
  reversalTag: {
    id: "inventory.tracking.reversalTag",
    defaultMessage: "reversal",
    description: "Tag on a reversal row",
  },
  reversedTag: {
    id: "inventory.tracking.reversedTag",
    defaultMessage: "reversed",
    description: "Tag on a reversed row",
  },
  noneYet: {
    id: "inventory.tracking.noneYet",
    defaultMessage: "None.",
    description: "Empty section",
  },
  contactQty: {
    id: "inventory.tracking.contactQty",
    defaultMessage: "{name}: {qty}",
    description: "Customer / supplier with quantity",
  },
  // ---- batch settings card -----------------------------------------------------------------
  settingsTitle: {
    id: "inventory.tracking.settingsTitle",
    defaultMessage: "Batches and expiry",
    description: "Card heading on Inventory settings",
  },
  policyLabel: {
    id: "inventory.tracking.policyLabel",
    defaultMessage: "Issuing an expired batch",
    description: "Radio group",
  },
  policyWarn: {
    id: "inventory.tracking.policyWarn",
    defaultMessage: "Warn and allow",
    description: "Option",
  },
  policyBlock: {
    id: "inventory.tracking.policyBlock",
    defaultMessage: "Block",
    description: "Option",
  },
  alertDays: {
    id: "inventory.tracking.alertDays",
    defaultMessage: "Expiry alert: days before a batch expires",
    description: "Field",
  },
  alertHelp: {
    id: "inventory.tracking.alertHelp",
    defaultMessage:
      "Sent daily to owners, admins and accountants (in the app; by email per their notification preferences).",
    description: "Field help",
  },
  save: { id: "inventory.tracking.save", defaultMessage: "Save", description: "Button" },
  saved: {
    id: "inventory.tracking.saved",
    defaultMessage: "Batch settings saved.",
    description: "Notice",
  },
  failed: {
    id: "inventory.tracking.failed",
    defaultMessage: "That didn't work. Review the values and try again.",
    description: "Error",
  },
});
