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
