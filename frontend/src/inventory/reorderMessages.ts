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
