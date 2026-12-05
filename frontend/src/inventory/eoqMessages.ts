import { defineMessages } from "@/i18n";

/** EOQ parameters grid (H-11-T12), `/o/:org/inventory/eoq`. */
export const eqm = defineMessages({
  title: {
    id: "inventory.eoq.title",
    defaultMessage: "EOQ parameters",
    description: "Page heading",
  },
  intro: {
    id: "inventory.eoq.intro",
    defaultMessage:
      "What the economic order quantity is calculated from: annual demand, ordering and holding costs, service level and lead time. Empty cells use the organisation defaults.",
    description: "Lead of the EOQ parameters page",
  },
  defaults: {
    id: "inventory.eoq.defaults",
    defaultMessage:
      "Defaults: lead time {lead} days · service level {service} % · holding cost {holding} % of unit cost a year · ordering cost {ordering}",
    description: "Organisation defaults line",
  },
  noDefault: {
    id: "inventory.eoq.noDefault",
    defaultMessage: "not set",
    description: "A default that isn't set",
  },
  search: {
    id: "inventory.eoq.search",
    defaultMessage: "Search items",
    description: "Search field label",
  },
  derive: {
    id: "inventory.eoq.derive",
    defaultMessage: "Derive from history ({count})",
    description: "Bulk action: annual demand and σ from sales history for the selected items",
  },
  deriveHelp: {
    id: "inventory.eoq.deriveHelp",
    defaultMessage:
      "Annual demand = average daily sales over the last {days} days × 365; σ = their standard deviation.",
    description: "Help under the derive action",
  },
  derived: {
    id: "inventory.eoq.derived",
    defaultMessage: "Derived {count, plural, one {# item} other {# items}} from sales history.",
    description: "Status",
  },
  save: {
    id: "inventory.eoq.save",
    defaultMessage: "Save changes ({count})",
    description: "Button",
  },
  saved: {
    id: "inventory.eoq.saved",
    defaultMessage: "Saved {count, plural, one {# row} other {# rows}}.",
    description: "Status",
  },
  fixErrors: {
    id: "inventory.eoq.fixErrors",
    defaultMessage: "Fix the highlighted cells: nothing was saved.",
    description: "Alert",
  },
  loadFailed: {
    id: "inventory.eoq.loadFailed",
    defaultMessage: "The EOQ parameters couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "inventory.eoq.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "inventory.eoq.empty",
    defaultMessage: "No tracked items match.",
    description: "Empty state",
  },
  colItem: { id: "inventory.eoq.colItem", defaultMessage: "Item", description: "Column" },
  colLocation: {
    id: "inventory.eoq.colLocation",
    defaultMessage: "Location",
    description: "Column",
  },
  colDemand: {
    id: "inventory.eoq.colDemand",
    defaultMessage: "Annual demand (D)",
    description: "Column",
  },
  colSigma: {
    id: "inventory.eoq.colSigma",
    defaultMessage: "σ daily demand",
    description: "Column",
  },
  colOrdering: {
    id: "inventory.eoq.colOrdering",
    defaultMessage: "Ordering cost (S)",
    description: "Column",
  },
  colHolding: {
    id: "inventory.eoq.colHolding",
    defaultMessage: "Holding cost (H)",
    description: "Column",
  },
  colHoldingMode: {
    id: "inventory.eoq.colHoldingMode",
    defaultMessage: "H as",
    description: "Column",
  },
  colService: {
    id: "inventory.eoq.colService",
    defaultMessage: "Service level %",
    description: "Column",
  },
  colSafety: {
    id: "inventory.eoq.colSafety",
    defaultMessage: "Safety stock",
    description: "Column",
  },
  colLead: {
    id: "inventory.eoq.colLead",
    defaultMessage: "Lead time (days)",
    description: "Column",
  },
  allLocations: {
    id: "inventory.eoq.allLocations",
    defaultMessage: "All locations",
    description: "Row for every location",
  },
  modeAmount: {
    id: "inventory.eoq.modeAmount",
    defaultMessage: "CAD / unit / year",
    description: "Holding cost mode",
  },
  modePercent: {
    id: "inventory.eoq.modePercent",
    defaultMessage: "% of unit cost",
    description: "Holding cost mode",
  },
  sourceDerived: {
    id: "inventory.eoq.sourceDerived",
    defaultMessage: "Derived",
    description: "Badge: demand derived from history",
  },
  cell: {
    id: "inventory.eoq.cell",
    defaultMessage: "{column} of {item}, {location}",
    description: "Accessible name of a grid cell",
  },
  select: {
    id: "inventory.eoq.select",
    defaultMessage: "Select {item}",
    description: "Row checkbox",
  },
  selectAll: {
    id: "inventory.eoq.selectAll",
    defaultMessage: "Select every item on the page",
    description: "Header checkbox",
  },
  leadSupplier: {
    id: "inventory.eoq.leadSupplier",
    defaultMessage: "supplier: {days}",
    description: "Lead time placeholder: the preferred supplier's",
  },
  leadDefault: {
    id: "inventory.eoq.leadDefault",
    defaultMessage: "default: {days}",
    description: "Lead time placeholder: the organisation default",
  },
  errNegative: {
    id: "inventory.eoq.errNegative",
    defaultMessage: "Enter zero or more.",
    description: "Validation",
  },
  errNumber: {
    id: "inventory.eoq.errNumber",
    defaultMessage: "Enter a number.",
    description: "Validation",
  },
  errHolding: {
    id: "inventory.eoq.errHolding",
    defaultMessage: "The holding cost must be above 0: the EOQ divides by it.",
    description: "Validation",
  },
  errService: {
    id: "inventory.eoq.errService",
    defaultMessage: "Between 50 and 99.99.",
    description: "Validation",
  },
  errLead: {
    id: "inventory.eoq.errLead",
    defaultMessage: "Whole days, at most 730.",
    description: "Validation",
  },
  previous: { id: "inventory.eoq.previous", defaultMessage: "Previous", description: "Pager" },
  next: { id: "inventory.eoq.next", defaultMessage: "Next", description: "Pager" },
  page: {
    id: "inventory.eoq.page",
    defaultMessage: "{from}–{to} of {count}",
    description: "Pager position",
  },
});
