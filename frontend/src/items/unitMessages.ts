import { defineMessages } from "@/i18n";

/**
 * Units of measure (H-02-T11…T14). Unit names come from the catalogue (translatable per unit);
 * unit codes (`ea`, `box`, `kg`) are data and are never translated.
 */
export const um = defineMessages({
  title: { id: "inventory.unit.title", defaultMessage: "Units of measure", description: "Heading" },
  intro: {
    id: "inventory.unit.intro",
    defaultMessage:
      "The units your items are bought, stocked and sold in. Stock is always held in an item's base unit.",
    description: "Lead under the heading",
  },
  search: {
    id: "inventory.unit.search",
    defaultMessage: "Search units",
    description: "Search box (code or name)",
  },
  all: {
    id: "inventory.unit.all",
    defaultMessage: "All {count}",
    description: "Dimension chip: every unit",
  },
  dimensionChip: {
    id: "inventory.unit.dimensionChip",
    defaultMessage: "{dimension} {count}",
    description: "Dimension chip: name and how many units",
  },
  filters: {
    id: "inventory.unit.filters",
    defaultMessage: "Filter by what the unit measures",
    description: "Accessible name of the dimension chips",
  },
  count: {
    id: "inventory.unit.dimension.count",
    defaultMessage: "Count",
    description: "Dimension",
  },
  mass: { id: "inventory.unit.dimension.mass", defaultMessage: "Mass", description: "Dimension" },
  volume: {
    id: "inventory.unit.dimension.volume",
    defaultMessage: "Volume",
    description: "Dimension",
  },
  length: {
    id: "inventory.unit.dimension.length",
    defaultMessage: "Length",
    description: "Dimension",
  },
  time: { id: "inventory.unit.dimension.time", defaultMessage: "Time", description: "Dimension" },
  code: { id: "inventory.unit.code", defaultMessage: "Code", description: "Column / field" },
  codeHint: {
    id: "inventory.unit.codeHint",
    defaultMessage:
      "Short, no spaces, starts with a letter (e.g. plt). Codes are never translated.",
    description: "Hint under the code field",
  },
  name: { id: "inventory.unit.name", defaultMessage: "Name", description: "Column / field" },
  nameFr: {
    id: "inventory.unit.nameFr",
    defaultMessage: "French name",
    description: "Field: the unit's name in French (optional)",
  },
  dimension: {
    id: "inventory.unit.measures",
    defaultMessage: "Measures",
    description: "Field: what the unit measures",
  },
  kind: { id: "inventory.unit.kind", defaultMessage: "Kind", description: "Column" },
  system: {
    id: "inventory.unit.system",
    defaultMessage: "System",
    description: "Badge: one of the default units",
  },
  custom: {
    id: "inventory.unit.custom",
    defaultMessage: "Custom",
    description: "Badge: a unit the organisation added",
  },
  inUse: { id: "inventory.unit.inUse", defaultMessage: "In use", description: "Column" },
  items: {
    id: "inventory.unit.items",
    defaultMessage: "{count, plural, one {# item} other {# items}}",
    description: "In-use badge: how many items use the unit",
  },
  inUseDetail: {
    id: "inventory.unit.inUseDetail",
    defaultMessage:
      "Used by {items, plural, one {# item} other {# items}} and {lines, plural, one {# document line} other {# document lines}}",
    description: "Accessible text of the in-use badge",
  },
  notInUse: {
    id: "inventory.unit.notInUse",
    defaultMessage: "Not used",
    description: "In-use column of an unused unit",
  },
  conversions: {
    id: "inventory.unit.conversions",
    defaultMessage: "Conversions",
    description: "Column: global conversions of the unit",
  },
  actions: { id: "inventory.unit.actions", defaultMessage: "Actions", description: "Column" },
  edit: { id: "inventory.unit.edit", defaultMessage: "Edit", description: "Button" },
  editUnit: {
    id: "inventory.unit.editUnit",
    defaultMessage: "Edit {code}",
    description: "Accessible name of a row's Edit button",
  },
  delete: { id: "inventory.unit.delete", defaultMessage: "Delete", description: "Button" },
  deleteUnit: {
    id: "inventory.unit.deleteUnit",
    defaultMessage: "Delete {code}",
    description: "Accessible name of a row's Delete button",
  },
  add: { id: "inventory.unit.add", defaultMessage: "Add unit", description: "Button" },
  addTitle: {
    id: "inventory.unit.addTitle",
    defaultMessage: "Add a unit",
    description: "Heading of the add form",
  },
  editTitle: {
    id: "inventory.unit.editTitle",
    defaultMessage: "Edit {code}",
    description: "Heading of the edit form",
  },
  systemCode: {
    id: "inventory.unit.systemCode",
    defaultMessage: "A default unit keeps its code; you can rename it.",
    description: "Hint when editing a default unit",
  },
  save: { id: "inventory.unit.save", defaultMessage: "Save", description: "Button" },
  cancel: { id: "inventory.unit.cancel", defaultMessage: "Cancel", description: "Button" },
  saved: {
    id: "inventory.unit.saved",
    defaultMessage: "{code} saved.",
    description: "Status after saving a unit",
  },
  deleted: {
    id: "inventory.unit.deleted",
    defaultMessage: "{code} deleted.",
    description: "Status after deleting a unit",
  },
  failedPlain: {
    id: "inventory.unit.failedPlain",
    defaultMessage: "That didn't work. Review the fields and try again.",
    description: "Generic refusal",
  },
  none: {
    id: "inventory.unit.none",
    defaultMessage: "No units match. Clear the search or add a unit.",
    description: "Empty state",
  },
  itemsLink: {
    id: "inventory.unit.itemsLink",
    defaultMessage: "Items",
    description: "Link back to the items list",
  },
  // ---- item editor: units section (H-02-T12) ----
  section: {
    id: "inventory.unit.section",
    defaultMessage: "Units",
    description: "Item editor section heading",
  },
  baseUnit: {
    id: "inventory.unit.baseUnit",
    defaultMessage: "Base unit (stock is held in it)",
    description: "Field",
  },
  purchaseUnit: {
    id: "inventory.unit.purchaseUnit",
    defaultMessage: "Purchase unit",
    description: "Field",
  },
  salesUnit: { id: "inventory.unit.salesUnit", defaultMessage: "Sales unit", description: "Field" },
  sameAsBase: {
    id: "inventory.unit.sameAsBase",
    defaultMessage: "Same as the base unit",
    description: "Empty choice of the purchase / sales unit",
  },
  precision: {
    id: "inventory.unit.precision",
    defaultMessage: "Quantity precision",
    description: "Field",
  },
  precisionOption: {
    id: "inventory.unit.precisionOption",
    defaultMessage: "{count, plural, =0 {No decimals} one {# decimal} other {# decimals}}",
    description: "Option of the precision field",
  },
  locked: {
    id: "inventory.unit.locked",
    defaultMessage: "Base unit locked — {reason}",
    description: "Why the base unit can't change",
  },
  conversionsTitle: {
    id: "inventory.unit.conversionsTitle",
    defaultMessage: "Conversions for this item",
    description: "Heading",
  },
  noConversions: {
    id: "inventory.unit.noConversions",
    defaultMessage: "No conversions yet. Add one, for example 1 box = 12 each.",
    description: "Empty state",
  },
  scope: { id: "inventory.unit.scope", defaultMessage: "Scope", description: "Column" },
  scopeItem: {
    id: "inventory.unit.scopeItem",
    defaultMessage: "This item",
    description: "Conversion scope",
  },
  scopeGlobal: {
    id: "inventory.unit.scopeGlobal",
    defaultMessage: "All items (global)",
    description: "Conversion scope",
  },
  from: { id: "inventory.unit.from", defaultMessage: "From unit", description: "Field" },
  to: { id: "inventory.unit.to", defaultMessage: "To unit", description: "Field" },
  factor: { id: "inventory.unit.factor", defaultMessage: "Factor", description: "Field" },
  factorHint: {
    id: "inventory.unit.factorHint",
    defaultMessage: "How many to-units one from-unit holds: 12 for 1 box = 12 each.",
    description: "Hint under the factor",
  },
  chooseUnit: {
    id: "inventory.unit.chooseUnit",
    defaultMessage: "Choose a unit",
    description: "Empty option",
  },
  addConversion: {
    id: "inventory.unit.addConversion",
    defaultMessage: "Add conversion",
    description: "Button",
  },
  removeConversion: {
    id: "inventory.unit.removeConversion",
    defaultMessage: "Remove {conversion}",
    description: "Accessible name of a conversion's Remove button",
  },
  remove: { id: "inventory.unit.remove", defaultMessage: "Remove", description: "Button" },
  saveFirst: {
    id: "inventory.unit.saveFirst",
    defaultMessage: "Save the item first, then add its conversions.",
    description: "Hint on a new item",
  },
  tester: {
    id: "inventory.unit.tester",
    defaultMessage: "Conversion tester",
    description: "Heading",
  },
  unitOption: {
    id: "inventory.unit.unitOption",
    defaultMessage: "{code} — {name}",
    description: "A unit in a list: its code (never translated) and name",
  },
  testerPlaceholder: {
    id: "inventory.unit.testerPlaceholder",
    defaultMessage: "2 box",
    description: "Placeholder of the tester: a quantity and a unit code",
  },
  testerInput: {
    id: "inventory.unit.testerInput",
    defaultMessage: "Quantity with a unit",
    description: "Field of the tester",
  },
  testerHint: {
    id: "inventory.unit.testerHint",
    defaultMessage:
      'Type a quantity with a unit ("2 case", "3bx", "24"); the result updates as you type.',
    description: "Hint of the tester",
  },
  testerResult: {
    id: "inventory.unit.testerResult",
    defaultMessage: "{quantity} {from} = {result} {to}",
    description: "Tester result: 2 box = 24 ea (codes are not translated)",
  },
  testerPath: {
    id: "inventory.unit.testerPath",
    defaultMessage: "via {path}",
    description: "Tester: the units followed",
  },
  unknownUnit: {
    id: "inventory.unit.unknownUnit",
    defaultMessage:
      "Numo9 doesn't know the unit “{unit}”. Pick a unit from the list, or add it under Units.",
    description: "A typed unit isn't in the catalogue",
  },
  badQuantity: {
    id: "inventory.unit.badQuantity",
    defaultMessage: "Type a quantity such as 24, 2 box or 2bx.",
    description: "The typed quantity can't be read",
  },
  catalogueLink: {
    id: "inventory.unit.catalogueLink",
    defaultMessage: "Manage units",
    description: "Link to the unit catalogue",
  },
  // ---- document grid (H-02-T13) ----
  unitColumn: { id: "inventory.unit.unitColumn", defaultMessage: "Unit", description: "Column" },
  baseQtyColumn: {
    id: "inventory.unit.baseQtyColumn",
    defaultMessage: "Base qty",
    description: "Column: the quantity in the item's base unit",
  },
  baseUnitNote: {
    id: "inventory.unit.baseUnitNote",
    defaultMessage: "base unit",
    description: "Unit picker note on the item's base unit",
  },
  noConversion: {
    id: "inventory.unit.noConversion",
    defaultMessage: "no conversion",
    description: "Unit picker note on a unit without a path",
  },
  conversionNote: {
    id: "inventory.unit.conversionNote",
    defaultMessage: "1 {from} = {factor} {to}",
    description: "Unit picker note: the unit's conversion to the item's base unit (codes)",
  },
  pricePerUnit: {
    id: "inventory.unit.pricePerUnit",
    defaultMessage: "Price per {unit}",
    description: "Hint: the unit price is per entered unit",
  },
});
