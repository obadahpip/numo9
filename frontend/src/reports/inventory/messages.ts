import { defineMessages } from "@/i18n";

/** Stock reports in the shared runner (H-07-T15): parameters and the GL tie-out card. */
export const ivm = defineMessages({
  groupBy: {
    id: "reports.inventory.groupBy",
    defaultMessage: "Group by",
    description: "Stock report parameter",
  },
  groupOption: {
    id: "reports.inventory.groupOption",
    defaultMessage:
      "{group, select, item {Item} category {Category} location {Location} other {{group}}}",
    description: "Group-by option",
  },
  location: {
    id: "reports.inventory.location",
    defaultMessage: "Location",
    description: "Stock report parameter",
  },
  allLocations: {
    id: "reports.inventory.allLocations",
    defaultMessage: "All locations",
    description: "Location parameter: no filter",
  },
  locationOption: {
    id: "reports.inventory.locationOption",
    defaultMessage: "{code} · {name}",
    description: "A location in the parameter",
  },
  measure: {
    id: "reports.inventory.measure",
    defaultMessage: "Show",
    description: "Stock aging parameter: value or quantity",
  },
  measureOption: {
    id: "reports.inventory.measureOption",
    defaultMessage: "{measure, select, value {Value} quantity {Quantity} other {{measure}}}",
    description: "Stock aging measure option",
  },
  item: {
    id: "reports.inventory.item",
    defaultMessage: "Item code or SKU",
    description: "Stock movement detail parameter",
  },
  tiesTitle: {
    id: "reports.inventory.tiesTitle",
    defaultMessage: "Ties to the GL",
    description: "Tie-out card: stock value = GL inventory balance",
  },
  differsTitle: {
    id: "reports.inventory.differsTitle",
    defaultMessage: "Differs from the GL by {difference}",
    description: "Tie-out card: a difference",
  },
  tieLine: {
    id: "reports.inventory.tieLine",
    defaultMessage: "Stock value {value} · GL inventory balance {gl}",
    description: "Tie-out card figures",
  },
  notBookSpecific: {
    id: "reports.inventory.notBookSpecific",
    defaultMessage:
      "Inventory isn't book-specific: the same figures in the accounting and tax books.",
    description: "Note in place of the book label",
  },
});
