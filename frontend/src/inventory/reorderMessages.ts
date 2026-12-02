import { defineMessages } from "@/i18n";

/** Reorder card on the item's Stock tab and the low-stock badges (H-07-T12). */
export const rm = defineMessages({
  cardTitle: {
    id: "inventory.reorder.cardTitle",
    defaultMessage: "Reorder",
    description: "Heading of the reorder card on the item's Stock tab",
  },
  cardIntro: {
    id: "inventory.reorder.cardIntro",
    defaultMessage:
      "Numo9 alerts you when stock at a location falls below its reorder point and suggests a purchase order.",
    description: "Lead of the reorder card",
  },
  codeName: {
    id: "inventory.reorder.codeName",
    defaultMessage: "{code} · {name}",
    description: "A location or item: code and name",
  },
  location: { id: "inventory.reorder.location", defaultMessage: "Location", description: "Column" },
  reorderPoint: {
    id: "inventory.reorder.reorderPoint",
    defaultMessage: "Reorder point",
    description: "Column / field: alert below this quantity",
  },
  reorderQty: {
    id: "inventory.reorder.reorderQty",
    defaultMessage: "Reorder qty",
    description: "Column / field: how much to order",
  },
  maxLevel: {
    id: "inventory.reorder.maxLevel",
    defaultMessage: "Max level",
    description: "Column / field: order up to this level",
  },
  useEoq: {
    id: "inventory.reorder.useEoq",
    defaultMessage: "Use EOQ",
    description: "Column / checkbox: order the economic order quantity",
  },
  alertOn: {
    id: "inventory.reorder.alertOn",
    defaultMessage: "Alert on",
    description: "Column: what the alert compares",
  },
  onHand: {
    id: "inventory.reorder.onHand",
    defaultMessage: "On hand",
    description: "Option / column",
  },
  available: {
    id: "inventory.reorder.available",
    defaultMessage: "Available",
    description: "Option / column: on hand − reserved",
  },
  stockNow: {
    id: "inventory.reorder.stockNow",
    defaultMessage: "Stock now",
    description: "Column: the location's quantity",
  },
  rowLabel: {
    id: "inventory.reorder.rowLabel",
    defaultMessage: "{field} at {location}",
    description: "Accessible name of a rule field: field and location",
  },
  zeroHelp: {
    id: "inventory.reorder.zeroHelp",
    defaultMessage:
      "Reorder point 0 = no alerts. Max level: order up to it, less on hand and on order. EOQ comes from the EOQ engine when it's on.",
    description: "Help under the reorder table",
  },
  eoqPending: {
    id: "inventory.reorder.eoqPending",
    defaultMessage: "EOQ isn't available yet: the reorder qty is used.",
    description: "Note: the EOQ engine (H-11) isn't built",
  },
  save: { id: "inventory.reorder.save", defaultMessage: "Save rules", description: "Button" },
  saved: {
    id: "inventory.reorder.saved",
    defaultMessage: "Reorder rules saved.",
    description: "Confirmation after saving",
  },
  notTracked: {
    id: "inventory.reorder.notTracked",
    defaultMessage: "Only tracked stock items have reorder points.",
    description: "Reorder card of a service or untracked item",
  },
  lowChip: {
    id: "inventory.reorder.lowChip",
    defaultMessage: "Low stock · below {point}",
    description: "Chip: the location is below its reorder point",
  },
  openSince: {
    id: "inventory.reorder.openSince",
    defaultMessage: "Below its reorder point since {date}",
    description: "When the open alert opened",
  },
  seeSuggestions: {
    id: "inventory.reorder.seeSuggestions",
    defaultMessage: "See reorder suggestions",
    description: "Link to the suggestions screen",
  },
  lowBadge: {
    id: "inventory.reorder.lowBadge",
    defaultMessage: "{count, plural, one {Low stock} other {Low stock · #}}",
    description: "Items list badge: locations below their reorder point",
  },
  lowBadgeTitle: {
    id: "inventory.reorder.lowBadgeTitle",
    defaultMessage:
      "{count, plural, one {# location is} other {# locations are}} below the reorder point",
    description: "Tooltip of the low-stock badge",
  },
  invalidNumber: {
    id: "inventory.reorder.invalidNumber",
    defaultMessage: "Enter zero or more.",
    description: "Field error",
  },
});

/** Reorder suggestions screen (H-07-T13, wireframe H-07.2). */
export const rsm = defineMessages({
  title: {
    id: "inventory.reorder.suggestions.title",
    defaultMessage: "Reorder suggestions",
    description: "Page heading",
  },
  countBadge: {
    id: "inventory.reorder.suggestions.countBadge",
    defaultMessage: "{count, plural, one {# to reorder} other {# to reorder}}",
    description: "Badge beside the heading: rows to order",
  },
  allLocations: {
    id: "inventory.reorder.suggestions.allLocations",
    defaultMessage: "All locations",
    description: "Location filter option",
  },
  locationFilter: {
    id: "inventory.reorder.suggestions.locationFilter",
    defaultMessage: "Location",
    description: "Filter label",
  },
  show: { id: "inventory.reorder.suggestions.show", defaultMessage: "Show", description: "Filter" },
  belowOnly: {
    id: "inventory.reorder.suggestions.belowOnly",
    defaultMessage: "Below reorder point",
    description: "Filter option",
  },
  everyRule: {
    id: "inventory.reorder.suggestions.everyRule",
    defaultMessage: "Every reorder rule",
    description: "Filter option",
  },
  create: {
    id: "inventory.reorder.suggestions.create",
    defaultMessage:
      "{count, plural, one {Create draft PO (# line)} other {Create draft POs (# lines)}}",
    description: "Button: create draft purchase orders from the selected rows",
  },
  shortcuts: {
    id: "inventory.reorder.suggestions.shortcuts",
    defaultMessage: "Space selects a row · p creates the draft POs",
    description: "Keyboard hint",
  },
  groupHeading: {
    id: "inventory.reorder.suggestions.groupHeading",
    defaultMessage: "{supplier} · {count, plural, one {# line} other {# lines}} · est. {total}",
    description: "Heading of a supplier group",
  },
  noSupplier: {
    id: "inventory.reorder.suggestions.noSupplier",
    defaultMessage: "No preferred supplier",
    description: "Heading of the group without a supplier",
  },
  chooseSupplier: {
    id: "inventory.reorder.suggestions.chooseSupplier",
    defaultMessage: "Choose supplier",
    description: "Supplier picker of a row without one",
  },
  select: {
    id: "inventory.reorder.suggestions.select",
    defaultMessage: "Select {item} at {location}",
    description: "Accessible name of a row checkbox",
  },
  qtyLabel: {
    id: "inventory.reorder.suggestions.qtyLabel",
    defaultMessage: "Quantity to order of {item} at {location}",
    description: "Accessible name of a row's quantity",
  },
  item: { id: "inventory.reorder.suggestions.item", defaultMessage: "Item", description: "Column" },
  onHand: {
    id: "inventory.reorder.suggestions.onHand",
    defaultMessage: "On hand",
    description: "Column",
  },
  onOrder: {
    id: "inventory.reorder.suggestions.onOrder",
    defaultMessage: "On order",
    description: "Column",
  },
  point: {
    id: "inventory.reorder.suggestions.point",
    defaultMessage: "Reorder point",
    description: "Column",
  },
  reorderQty: {
    id: "inventory.reorder.suggestions.reorderQty",
    defaultMessage: "Reorder qty / EOQ",
    description: "Column",
  },
  suggested: {
    id: "inventory.reorder.suggestions.suggested",
    defaultMessage: "Suggested qty",
    description: "Column",
  },
  unitCost: {
    id: "inventory.reorder.suggestions.unitCost",
    defaultMessage: "Unit cost",
    description: "Column",
  },
  supplier: {
    id: "inventory.reorder.suggestions.supplier",
    defaultMessage: "Supplier",
    description: "Column",
  },
  moq: {
    id: "inventory.reorder.suggestions.moq",
    defaultMessage: "{base} → {qty} (min. order {moq})",
    description: "Suggested qty rounded up to the supplier's minimum order quantity",
  },
  covered: {
    id: "inventory.reorder.suggestions.covered",
    defaultMessage: "Covered by on order",
    description: "The open POs already reach the reorder point",
  },
  eoqUnavailable: {
    id: "inventory.reorder.suggestions.eoqUnavailable",
    defaultMessage: "EOQ not available yet — reorder qty used",
    description: "Explainer: the EOQ engine isn't built",
  },
  eoqUsed: {
    id: "inventory.reorder.suggestions.eoqUsed",
    defaultMessage: "EOQ {eoq}",
    description: "Explainer: the EOQ used",
  },
  explain: {
    id: "inventory.reorder.suggestions.explain",
    defaultMessage:
      "Suggested = max(reorder qty or EOQ, max level − (on hand + on order)), rounded up to the supplier's minimum order.",
    description: "How the suggested quantity is computed",
  },
  empty: {
    id: "inventory.reorder.suggestions.empty",
    defaultMessage: "Every item is above its reorder point.",
    description: "Empty state title",
  },
  emptyBody: {
    id: "inventory.reorder.suggestions.emptyBody",
    defaultMessage:
      "Set reorder points on an item's Stock tab; items that fall below them show here.",
    description: "Empty state body",
  },
  reviewTitle: {
    id: "inventory.reorder.suggestions.reviewTitle",
    defaultMessage: "{count, plural, one {# draft PO created} other {# draft POs created}}",
    description: "Review drawer title",
  },
  reviewRow: {
    id: "inventory.reorder.suggestions.reviewRow",
    defaultMessage:
      "Draft PO · {supplier} · {lines, plural, one {# line} other {# lines}} · {total}",
    description: "A draft PO in the review drawer",
  },
  open: { id: "inventory.reorder.suggestions.open", defaultMessage: "Open", description: "Link" },
  submitAll: {
    id: "inventory.reorder.suggestions.submitAll",
    defaultMessage: "Submit for approval",
    description: "Button: submit the drafts",
  },
  submitted: {
    id: "inventory.reorder.suggestions.submitted",
    defaultMessage: "Submitted for approval.",
    description: "Confirmation",
  },
  close: {
    id: "inventory.reorder.suggestions.close",
    defaultMessage: "Close",
    description: "Button",
  },
  loadFailed: {
    id: "inventory.reorder.suggestions.loadFailed",
    defaultMessage: "We couldn't load the suggestions.",
    description: "Error state",
  },
  retry: {
    id: "inventory.reorder.suggestions.retry",
    defaultMessage: "Try again",
    description: "Button",
  },
});

/** Stock-take screens (H-07-T14, wireframe H-07.3): list, counting (375 px), variance review. */
export const stm = defineMessages({
  listTitle: {
    id: "inventory.stockTake.listTitle",
    defaultMessage: "Stock takes",
    description: "Page heading",
  },
  newTitle: {
    id: "inventory.stockTake.newTitle",
    defaultMessage: "New stock take",
    description: "Button / dialog title",
  },
  location: {
    id: "inventory.stockTake.location",
    defaultMessage: "Location",
    description: "Field",
  },
  chooseLocation: {
    id: "inventory.stockTake.chooseLocation",
    defaultMessage: "Choose a location",
    description: "Placeholder",
  },
  blind: {
    id: "inventory.stockTake.blind",
    defaultMessage: "Blind count (hide the system quantities until the count is submitted)",
    description: "Switch",
  },
  create: { id: "inventory.stockTake.create", defaultMessage: "Create", description: "Button" },
  cancelDialog: {
    id: "inventory.stockTake.cancelDialog",
    defaultMessage: "Cancel",
    description: "Button: close the dialog",
  },
  number: { id: "inventory.stockTake.number", defaultMessage: "Number", description: "Column" },
  status: { id: "inventory.stockTake.status", defaultMessage: "Status", description: "Column" },
  started: { id: "inventory.stockTake.started", defaultMessage: "Started", description: "Column" },
  draftName: {
    id: "inventory.stockTake.draftName",
    defaultMessage: "Draft stock take",
    description: "A stock take not started yet (no number)",
  },
  statusLabel: {
    id: "inventory.stockTake.statusLabel",
    defaultMessage:
      "{status, select, draft {Draft} counting {Counting} submitted {Submitted} approved {Approved} cancelled {Cancelled} other {{status}}}",
    description: "Stock-take status",
  },
  empty: {
    id: "inventory.stockTake.empty",
    defaultMessage: "No stock takes yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "inventory.stockTake.emptyBody",
    defaultMessage:
      "Count a location: Numo9 takes a snapshot when you start, keeps selling meanwhile, and posts the differences as a stock-count adjustment when approved.",
    description: "Empty state body",
  },
  heading: {
    id: "inventory.stockTake.heading",
    defaultMessage: "{name} · {location}",
    description: "Stock take heading: number and location",
  },
  meta: {
    id: "inventory.stockTake.meta",
    defaultMessage: "Started {date} by {person} · {lines, plural, one {# line} other {# lines}}",
    description: "Under the heading",
  },
  blindOn: {
    id: "inventory.stockTake.blindOn",
    defaultMessage: "Blind count",
    description: "Badge: the snapshot is hidden",
  },
  start: {
    id: "inventory.stockTake.start",
    defaultMessage: "Start count",
    description: "Button: take the snapshot",
  },
  startHelp: {
    id: "inventory.stockTake.startHelp",
    defaultMessage:
      "Starting takes a snapshot of what the system holds at this location. Sales and receipts continue during the count.",
    description: "Help on a draft",
  },
  progress: {
    id: "inventory.stockTake.progress",
    defaultMessage: "{counted} of {lines} counted",
    description: "Counting progress",
  },
  scan: {
    id: "inventory.stockTake.scan",
    defaultMessage: "Scan or type item, SKU, barcode, batch or serial",
    description: "Find field",
  },
  scanCamera: {
    id: "inventory.stockTake.scanCamera",
    defaultMessage: "Scan with camera",
    description: "Button",
  },
  stopCamera: {
    id: "inventory.stockTake.stopCamera",
    defaultMessage: "Stop camera",
    description: "Button",
  },
  camera: {
    id: "inventory.stockTake.camera",
    defaultMessage: "Camera preview",
    description: "Accessible name of the camera preview",
  },
  noCamera: {
    id: "inventory.stockTake.noCamera",
    defaultMessage: "We couldn't open the camera. Type or use a scanner instead.",
    description: "Camera error",
  },
  notFound: {
    id: "inventory.stockTake.notFound",
    defaultMessage: "{code} isn't on this count. Add it as a found item if it's here.",
    description: "Scan of an unknown code",
  },
  found: {
    id: "inventory.stockTake.found",
    defaultMessage: "{item}: {qty}",
    description: "Scan result: the line and its new count",
  },
  minus: {
    id: "inventory.stockTake.minus",
    defaultMessage: "One less {item}",
    description: "Accessible name of the − button",
  },
  plus: {
    id: "inventory.stockTake.plus",
    defaultMessage: "One more {item}",
    description: "Accessible name of the + button",
  },
  minusSign: {
    id: "inventory.stockTake.minusSign",
    defaultMessage: "−",
    description: "Visible text of the one-less stepper button",
  },
  plusSign: {
    id: "inventory.stockTake.plusSign",
    defaultMessage: "+",
    description: "Visible text of the one-more stepper button",
  },
  countLabel: {
    id: "inventory.stockTake.countLabel",
    defaultMessage: "Counted {item}",
    description: "Accessible name of a count field",
  },
  lineName: {
    id: "inventory.stockTake.lineName",
    defaultMessage: "{code} {name}",
    description: "A line: item code and name",
  },
  lineBatch: {
    id: "inventory.stockTake.lineBatch",
    defaultMessage: "{code} {name} · batch {number}",
    description: "A batch line: item code, name and batch number",
  },
  lineSerial: {
    id: "inventory.stockTake.lineSerial",
    defaultMessage: "{code} {name} · serial {number}",
    description: "A serial line: item code, name and serial number",
  },
  system: {
    id: "inventory.stockTake.system",
    defaultMessage: "System {qty}",
    description: "The snapshot quantity (not blind)",
  },
  save: { id: "inventory.stockTake.save", defaultMessage: "Save counts", description: "Button" },
  savedCounts: {
    id: "inventory.stockTake.savedCounts",
    defaultMessage: "Counts saved.",
    description: "Confirmation",
  },
  addFound: {
    id: "inventory.stockTake.addFound",
    defaultMessage: "Add a found item",
    description: "Section / button",
  },
  itemCode: {
    id: "inventory.stockTake.itemCode",
    defaultMessage: "Item code or SKU",
    description: "Field",
  },
  batchOrSerial: {
    id: "inventory.stockTake.batchOrSerial",
    defaultMessage: "Batch or serial (if tracked)",
    description: "Field",
  },
  qty: { id: "inventory.stockTake.qty", defaultMessage: "Quantity", description: "Field" },
  add: { id: "inventory.stockTake.add", defaultMessage: "Add", description: "Button" },
  unknownItem: {
    id: "inventory.stockTake.unknownItem",
    defaultMessage: "No item has the code or SKU {code}.",
    description: "Error",
  },
  zeroRest: {
    id: "inventory.stockTake.zeroRest",
    defaultMessage: "Count the rest as zero",
    description: "Checkbox on submit",
  },
  submit: {
    id: "inventory.stockTake.submit",
    defaultMessage: "Submit count",
    description: "Button",
  },
  reopen: {
    id: "inventory.stockTake.reopen",
    defaultMessage: "Back to counting",
    description: "Button",
  },
  approve: {
    id: "inventory.stockTake.approve",
    defaultMessage: "Approve — post count adjustment",
    description: "Button",
  },
  approveHelp: {
    id: "inventory.stockTake.approveHelp",
    defaultMessage:
      "Approving posts one adjustment with reason Stock count for the variances. Expected = snapshot + movements since the start.",
    description: "Help on the review",
  },
  sodBlocked: {
    id: "inventory.stockTake.sodBlocked",
    defaultMessage: "You counted this stock take, so someone else has to approve it.",
    description: "Segregation of duties note",
  },
  cancel: {
    id: "inventory.stockTake.cancel",
    defaultMessage: "Cancel stock take",
    description: "Button",
  },
  item: { id: "inventory.stockTake.item", defaultMessage: "Item", description: "Column" },
  snapshot: {
    id: "inventory.stockTake.snapshot",
    defaultMessage: "Snapshot",
    description: "Column",
  },
  moved: {
    id: "inventory.stockTake.moved",
    defaultMessage: "Moved since",
    description: "Column: movements since the start",
  },
  expected: {
    id: "inventory.stockTake.expected",
    defaultMessage: "Expected",
    description: "Column",
  },
  counted: { id: "inventory.stockTake.counted", defaultMessage: "Counted", description: "Column" },
  variance: {
    id: "inventory.stockTake.variance",
    defaultMessage: "Variance",
    description: "Column",
  },
  adjustment: {
    id: "inventory.stockTake.adjustment",
    defaultMessage: "Count adjustment {number}",
    description: "Link to the posted adjustment",
  },
  noVariance: {
    id: "inventory.stockTake.noVariance",
    defaultMessage: "No differences: nothing was posted.",
    description: "Approved without variances",
  },
  printSheet: {
    id: "inventory.stockTake.printSheet",
    defaultMessage: "Print count sheet (PDF)",
    description: "Link",
  },
  back: {
    id: "inventory.stockTake.back",
    defaultMessage: "All stock takes",
    description: "Link back to the list",
  },
  loadFailed: {
    id: "inventory.stockTake.loadFailed",
    defaultMessage: "We couldn't load the stock take.",
    description: "Error state",
  },
  retry: { id: "inventory.stockTake.retry", defaultMessage: "Try again", description: "Button" },
});
