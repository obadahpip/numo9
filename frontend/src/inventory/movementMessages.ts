import { defineMessages } from "@/i18n";

/** Movement list and drill links (H-04-T16). */
export const mm = defineMessages({
  title: {
    id: "inventory.movement.title",
    defaultMessage: "Stock movements",
    description: "Heading",
  },
  intro: {
    id: "inventory.movement.intro",
    defaultMessage:
      "Every change of stock, read-only. Corrections are reversals (↺); each row opens its document and its journal.",
    description: "Lead under the heading",
  },
  search: {
    id: "inventory.movement.search",
    defaultMessage: "Item, SKU, document or journal no.",
    description: "Search box",
  },
  types: {
    id: "inventory.movement.types",
    defaultMessage: "Filter by type",
    description: "Accessible name of the type chips",
  },
  all: { id: "inventory.movement.all", defaultMessage: "All {count}", description: "Chip" },
  chip: {
    id: "inventory.movement.chip",
    defaultMessage: "{type} {count}",
    description: "Type chip: name and count",
  },
  reversals: {
    id: "inventory.movement.reversals",
    defaultMessage: "Reversals",
    description: "Chip name",
  },
  location: { id: "inventory.movement.location", defaultMessage: "Location", description: "Field" },
  allLocations: {
    id: "inventory.movement.allLocations",
    defaultMessage: "All locations",
    description: "Option",
  },
  from: { id: "inventory.movement.from", defaultMessage: "From", description: "Date field" },
  to: { id: "inventory.movement.to", defaultMessage: "To", description: "Date field" },
  filteredBySource: {
    id: "inventory.movement.filteredBySource",
    defaultMessage: "Movements of one document",
    description: "Notice when the list is filtered to a source document",
  },
  filteredByJournal: {
    id: "inventory.movement.filteredByJournal",
    defaultMessage: "Movements posted by one journal",
    description: "Notice when the list is filtered to a journal",
  },
  clearFilter: {
    id: "inventory.movement.clearFilter",
    defaultMessage: "Show all movements",
    description: "Link",
  },
  date: { id: "inventory.movement.date", defaultMessage: "Date", description: "Column" },
  type: { id: "inventory.movement.type", defaultMessage: "Type", description: "Column" },
  item: { id: "inventory.movement.item", defaultMessage: "Item", description: "Column" },
  qty: { id: "inventory.movement.qty", defaultMessage: "Qty", description: "Column" },
  unitCost: {
    id: "inventory.movement.unitCost",
    defaultMessage: "Unit cost",
    description: "Column",
  },
  value: { id: "inventory.movement.value", defaultMessage: "Value", description: "Column" },
  source: { id: "inventory.movement.source", defaultMessage: "Source", description: "Column" },
  journal: { id: "inventory.movement.journal", defaultMessage: "Journal", description: "Column" },
  reversal: {
    id: "inventory.movement.reversal",
    defaultMessage: "{type} ↺",
    description: "Type of a reversal",
  },
  noJournal: {
    id: "inventory.movement.noJournal",
    defaultMessage: "No journal",
    description: "A transfer posts none",
  },
  stockCard: {
    id: "inventory.movement.stockCard",
    defaultMessage: "Stock card of {item} at {location}",
    description: "Row link (accessible name)",
  },
  shown: {
    id: "inventory.movement.shown",
    defaultMessage: "Showing {shown} of {count}",
    description: "Count under the list",
  },
  more: { id: "inventory.movement.more", defaultMessage: "Load more", description: "Button" },
  none: {
    id: "inventory.movement.none",
    defaultMessage: "No stock movements match.",
    description: "Empty state",
  },
  journalLink: {
    id: "inventory.movement.journalLink",
    defaultMessage: "Stock movements",
    description: "Journal viewer: label of the link to the movements a journal posted",
  },
  journalLinkValue: {
    id: "inventory.movement.journalLinkValue",
    defaultMessage: "Open the stock movements of this journal",
    description: "Journal viewer: link text",
  },
});
