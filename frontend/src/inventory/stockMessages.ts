import { defineMessages } from "@/i18n";

/** On-hand pivot (H-03-T10), stock card (H-03-T11) and the item's Stock tab (H-03-T12). */
export const sm = defineMessages({
  pivotTitle: {
    id: "inventory.stock.pivotTitle",
    defaultMessage: "Stock on hand",
    description: "Heading of the on-hand pivot",
  },
  pivotIntro: {
    id: "inventory.stock.pivotIntro",
    defaultMessage:
      "On hand per item and location in each item's base unit — the sum of its stock movements up to the date.",
    description: "Lead under the heading",
  },
  location: { id: "inventory.stock.location", defaultMessage: "Location", description: "Field" },
  allLocations: {
    id: "inventory.stock.allLocations",
    defaultMessage: "All locations",
    description: "Location switcher option",
  },
  includeInside: {
    id: "inventory.stock.includeInside",
    defaultMessage: "Include the locations inside",
    description: "Checkbox: zones and bins count in a parent's figures",
  },
  asAt: { id: "inventory.stock.asAt", defaultMessage: "As at", description: "Date field" },
  search: {
    id: "inventory.stock.search",
    defaultMessage: "Search items",
    description: "Search box (code, name or SKU)",
  },
  chips: {
    id: "inventory.stock.chips",
    defaultMessage: "Filter by stock",
    description: "Accessible name of the stock chips",
  },
  chipAll: { id: "inventory.stock.chipAll", defaultMessage: "All {count}", description: "Chip" },
  chipIn: {
    id: "inventory.stock.chipIn",
    defaultMessage: "In stock {count}",
    description: "Chip: items with stock",
  },
  chipOut: {
    id: "inventory.stock.chipOut",
    defaultMessage: "Out {count}",
    description: "Chip: items with none",
  },
  chipBack: {
    id: "inventory.stock.chipBack",
    defaultMessage: "Back-ordered {count}",
    description: "Chip: items below zero",
  },
  item: { id: "inventory.stock.item", defaultMessage: "Item", description: "Column" },
  total: { id: "inventory.stock.total", defaultMessage: "On hand", description: "Column" },
  reserved: { id: "inventory.stock.reserved", defaultMessage: "Reserved", description: "Column" },
  available: {
    id: "inventory.stock.available",
    defaultMessage: "Available",
    description: "Column",
  },
  onOrder: { id: "inventory.stock.onOrder", defaultMessage: "On order", description: "Column" },
  out: { id: "inventory.stock.out", defaultMessage: "Out", description: "Stock chip on a row" },
  backOrdered: {
    id: "inventory.stock.backOrdered",
    defaultMessage: "Back-order",
    description: "Stock chip on a row (below zero)",
  },
  export: { id: "inventory.stock.export", defaultMessage: "Export CSV", description: "Button" },
  rowsShown: {
    id: "inventory.stock.rowsShown",
    defaultMessage: "{count, plural, one {# item} other {# items}}",
    description: "Count under the pivot",
  },
  none: {
    id: "inventory.stock.none",
    defaultMessage: "No tracked items match.",
    description: "Empty state",
  },
  openCard: {
    id: "inventory.stock.openCard",
    defaultMessage: "{qty}: stock card of {item} at {location}",
    description: "Accessible name of a quantity link",
  },
  cardTitle: {
    id: "inventory.stock.cardTitle",
    defaultMessage: "Stock card",
    description: "Heading of the stock card",
  },
  tabDetails: { id: "inventory.stock.tabDetails", defaultMessage: "Details", description: "Tab" },
  tabStock: { id: "inventory.stock.tabStock", defaultMessage: "Stock", description: "Tab" },
  tabs: {
    id: "inventory.stock.tabs",
    defaultMessage: "Item sections",
    description: "Accessible name of the item tabs",
  },
  tileOnHand: { id: "inventory.stock.tileOnHand", defaultMessage: "On hand", description: "Tile" },
  tileReserved: {
    id: "inventory.stock.tileReserved",
    defaultMessage: "Reserved",
    description: "Tile",
  },
  tileAvailable: {
    id: "inventory.stock.tileAvailable",
    defaultMessage: "Available",
    description: "Tile",
  },
  tileOnOrder: {
    id: "inventory.stock.tileOnOrder",
    defaultMessage: "On order",
    description: "Tile",
  },
  backorderOn: {
    id: "inventory.stock.backorderOn",
    defaultMessage: "Back-ordering is on: issues may take this item below zero.",
    description: "Note under the tiles",
  },
  backorderOff: {
    id: "inventory.stock.backorderOff",
    defaultMessage: "Back-ordering is off: issues beyond on hand are refused.",
    description: "Note under the tiles",
  },
  from: { id: "inventory.stock.from", defaultMessage: "From", description: "Date field" },
  to: { id: "inventory.stock.to", defaultMessage: "To", description: "Date field" },
  type: { id: "inventory.stock.type", defaultMessage: "Type", description: "Field" },
  allTypes: {
    id: "inventory.stock.allTypes",
    defaultMessage: "All types",
    description: "Type filter option",
  },
  date: { id: "inventory.stock.date", defaultMessage: "Date", description: "Column" },
  in: { id: "inventory.stock.in", defaultMessage: "In", description: "Column: quantity in" },
  outQty: {
    id: "inventory.stock.outQty",
    defaultMessage: "Out",
    description: "Column: quantity out",
  },
  running: {
    id: "inventory.stock.running",
    defaultMessage: "Running qty",
    description: "Column",
  },
  unitCost: { id: "inventory.stock.unitCost", defaultMessage: "Unit cost", description: "Column" },
  value: { id: "inventory.stock.value", defaultMessage: "Value", description: "Column" },
  source: { id: "inventory.stock.source", defaultMessage: "Source", description: "Column" },
  journal: { id: "inventory.stock.journal", defaultMessage: "Journal", description: "Column" },
  opening: {
    id: "inventory.stock.opening",
    defaultMessage: "Opening",
    description: "First row: quantity before the period",
  },
  closing: {
    id: "inventory.stock.closing",
    defaultMessage: "Closing",
    description: "Last row: quantity at the end",
  },
  noMovements: {
    id: "inventory.stock.noMovements",
    defaultMessage:
      "No stock movements yet — receive a purchase order or add an opening adjustment.",
    description: "Empty state of the stock card",
  },
  reversal: {
    id: "inventory.stock.reversal",
    defaultMessage: "{type} (reversal)",
    description: "Type of a movement that reverses another",
  },
  noJournal: {
    id: "inventory.stock.noJournal",
    defaultMessage: "No journal",
    description: "A movement that posted nothing (transfer)",
  },
  baseUnit: {
    id: "inventory.stock.baseUnit",
    defaultMessage: "Quantities in {unit}",
    description: "Note: the base unit of the item",
  },
  loading: { id: "inventory.stock.loading", defaultMessage: "Loading…", description: "Status" },
});
