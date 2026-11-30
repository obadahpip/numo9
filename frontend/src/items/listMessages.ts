import { defineMessages } from "@/i18n";

/** The items list (H-01-T16): category tree, type and status chips, grid, badges, saved views. */
export const itm = defineMessages({
  title: { id: "inventory.item.list.title", defaultMessage: "Items", description: "Heading" },
  addItem: {
    id: "inventory.item.list.addItem",
    defaultMessage: "Add item",
    description: "Link to a new item (keyboard: N)",
  },
  priceLists: {
    id: "inventory.item.list.priceLists",
    defaultMessage: "Price lists",
    description: "Link to the price lists screen",
  },
  importItems: {
    id: "inventory.item.list.import",
    defaultMessage: "Import or export",
    description: "Link to the item import and export",
  },
  caption: {
    id: "inventory.item.list.caption",
    defaultMessage: "Items",
    description: "Accessible name of the items grid",
  },
  search: {
    id: "inventory.item.list.search",
    defaultMessage: "Search name, code, SKU or barcode",
    description: "Placeholder of the search box (keyboard: /)",
  },
  results: {
    id: "inventory.item.list.results",
    defaultMessage: "{shown, number} of {total, number} items",
    description: "Live region: rows shown of the matching items",
  },
  loading: {
    id: "inventory.item.list.loading",
    defaultMessage: "Loading items…",
    description: "Live region while the list loads",
  },
  categories: {
    id: "inventory.item.list.categories",
    defaultMessage: "Categories",
    description: "Heading of the category tree filter",
  },
  allCategories: {
    id: "inventory.item.list.allCategories",
    defaultMessage: "All categories",
    description: "Category filter: every item",
  },
  noCategory: {
    id: "inventory.item.list.noCategory",
    defaultMessage: "No category",
    description: "Category filter: items without a category",
  },
  categoryCount: {
    id: "inventory.item.list.categoryCount",
    defaultMessage: "{name} ({count, number})",
    description: "A category of the tree with how many items it holds",
  },
  types: {
    id: "inventory.item.list.types",
    defaultMessage: "Item types",
    description: "Accessible name of the type chips",
  },
  typeChip: {
    id: "inventory.item.list.typeChip",
    defaultMessage:
      "{type, select, all {All types} tracked {Tracked stock} untracked {Untracked goods} service {Services} other {Other}} ({count, number})",
    description: "A type chip with how many active items of that type there are",
  },
  typeChipGated: {
    id: "inventory.item.list.typeChipGated",
    defaultMessage: "Tracked stock (Inventory product)",
    description: "The tracked chip when the package has no Inventory product",
  },
  statuses: {
    id: "inventory.item.list.statuses",
    defaultMessage: "Item status",
    description: "Accessible name of the status chips",
  },
  statusChip: {
    id: "inventory.item.list.statusChip",
    defaultMessage: "{status, select, active {Active} archived {Archived} all {All} other {Other}}",
    description: "A status chip of the items list",
  },
  code: { id: "inventory.item.list.code", defaultMessage: "Code", description: "Column" },
  name: { id: "inventory.item.list.name", defaultMessage: "Name", description: "Column" },
  type: { id: "inventory.item.list.type", defaultMessage: "Type", description: "Column" },
  sku: { id: "inventory.item.list.sku", defaultMessage: "SKU", description: "Column" },
  barcode: { id: "inventory.item.list.barcode", defaultMessage: "Barcode", description: "Column" },
  category: {
    id: "inventory.item.list.category",
    defaultMessage: "Category",
    description: "Column",
  },
  salesPrice: {
    id: "inventory.item.list.salesPrice",
    defaultMessage: "Sale price",
    description: "Column: the base sale price",
  },
  purchasePrice: {
    id: "inventory.item.list.purchasePrice",
    defaultMessage: "Cost",
    description: "Column: the base cost",
  },
  stock: {
    id: "inventory.item.list.stock",
    defaultMessage: "Stock",
    description: "Column: stock badge",
  },
  margin: {
    id: "inventory.item.list.margin",
    defaultMessage: "Margin",
    description: "Column: margin badge",
  },
  marginBadge: {
    id: "inventory.item.list.marginBadge",
    defaultMessage: "{pct} %",
    description: "Margin badge: the base margin in per cent",
  },
  noMargin: {
    id: "inventory.item.list.noMargin",
    defaultMessage: "No price or cost",
    description: "Margin badge when the base price or cost is missing",
  },
  stockPending: {
    id: "inventory.item.list.stockPending",
    defaultMessage: "Counted once stock is set up",
    description: "Stock badge of a tracked item before locations and stock on hand exist",
  },
  stockOnHand: {
    id: "inventory.item.list.stockOnHand",
    defaultMessage: "{qty} on hand",
    description: "Stock badge of a tracked item",
  },
  notStocked: {
    id: "inventory.item.list.notStocked",
    defaultMessage: "Not stocked",
    description: "Stock badge of a service or untracked item",
  },
  archivedBadge: {
    id: "inventory.item.list.archivedBadge",
    defaultMessage: "Archived",
    description: "Badge of an archived item",
  },
  typeLabel: {
    id: "inventory.item.list.typeLabel",
    defaultMessage:
      "{type, select, tracked {Tracked stock} untracked {Untracked goods} service {Service} other {Other}}",
    description: "The item type in the list",
  },
  emptyTitle: {
    id: "inventory.item.list.emptyTitle",
    defaultMessage: "No items yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "inventory.item.list.emptyBody",
    defaultMessage: "Add your first item, import a list, or scan a barcode.",
    description: "Empty state body",
  },
  scanFirst: {
    id: "inventory.item.list.scanFirst",
    defaultMessage: "Scan a barcode",
    description: "Empty state action: a new item from a scanned barcode",
  },
  noResults: {
    id: "inventory.item.list.noResults",
    defaultMessage: "No items match the search or the filters.",
    description: "No results state",
  },
  failed: {
    id: "inventory.item.list.failed",
    defaultMessage: "The items couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "inventory.item.list.retry", defaultMessage: "Try again", description: "Button" },
  readOnly: {
    id: "inventory.item.list.readOnly",
    defaultMessage: "You can see the items but not change them.",
    description: "Notice when the person may only view items",
  },
  more: {
    id: "inventory.item.list.more",
    defaultMessage: "Show more",
    description: "Loads the next page of items",
  },
  keyboardHint: {
    id: "inventory.item.list.keyboardHint",
    defaultMessage:
      "Keyboard: / searches, N adds an item, J and K move between rows, Enter opens, X selects.",
    description: "Hint under the items grid",
  },
  viewNotSaved: {
    id: "inventory.item.list.viewNotSaved",
    defaultMessage: "The view couldn't be saved. Try another name.",
    description: "Saving a view failed",
  },
});
