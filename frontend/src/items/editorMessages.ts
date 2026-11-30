import { defineMessages } from "@/i18n";

/** The item editor (H-01-T17): sections, the type chooser, pickers and the account preview. */
export const iem = defineMessages({
  newTitle: {
    id: "inventory.item.form.newTitle",
    defaultMessage: "New item",
    description: "Heading",
  },
  title: {
    id: "inventory.item.form.title",
    defaultMessage: "{code} {name}",
    description: "Heading of an existing item: its code and name",
  },
  backToList: {
    id: "inventory.item.form.backToList",
    defaultMessage: "All items",
    description: "Link back to the items list",
  },
  basics: {
    id: "inventory.item.form.basics",
    defaultMessage: "The basics",
    description: "Section: name, code, type, price and tax code",
  },
  name: { id: "inventory.item.form.name.label", defaultMessage: "Name", description: "Field" },
  code: { id: "inventory.item.form.code.label", defaultMessage: "Code", description: "Field" },
  codeHint: {
    id: "inventory.item.form.code.hint",
    defaultMessage: "Short and unique, e.g. CH-100. It's how lines and imports find the item.",
    description: "Help under the code field",
  },
  type: { id: "inventory.item.form.type.label", defaultMessage: "Type", description: "Field" },
  typeTracked: {
    id: "inventory.item.form.type.tracked",
    defaultMessage: "Tracked stock",
    description: "Type option",
  },
  typeTrackedHelp: {
    id: "inventory.item.form.type.trackedHelp",
    defaultMessage: "Numo9 counts it and posts the cost of goods sold when you sell it.",
    description: "Description of the tracked type",
  },
  typeUntracked: {
    id: "inventory.item.form.type.untracked",
    defaultMessage: "Untracked goods",
    description: "Type option",
  },
  typeUntrackedHelp: {
    id: "inventory.item.form.type.untrackedHelp",
    defaultMessage: "Goods you buy or sell without counting them, such as supplies.",
    description: "Description of the untracked type",
  },
  typeService: {
    id: "inventory.item.form.type.service",
    defaultMessage: "Service",
    description: "Type option",
  },
  typeServiceHelp: {
    id: "inventory.item.form.type.serviceHelp",
    defaultMessage: "Work or time you bill. Never affects stock.",
    description: "Description of the service type",
  },
  typeGated: {
    id: "inventory.item.form.type.gated",
    defaultMessage: "Tracked stock is part of the Inventory product, which isn't in this package.",
    description: "Under the tracked option when the package has no Inventory product",
  },
  salesPrice: {
    id: "inventory.item.form.salesPrice.label",
    defaultMessage: "Sale price",
    description: "Field: the base sale price",
  },
  salesTax: {
    id: "inventory.item.form.salesTax.label",
    defaultMessage: "Sales tax code",
    description: "Field",
  },
  identifiers: {
    id: "inventory.item.form.identifiers",
    defaultMessage: "Identifiers",
    description: "Section: SKU, barcode, category",
  },
  sku: { id: "inventory.item.form.sku.label", defaultMessage: "SKU", description: "Field" },
  barcode: {
    id: "inventory.item.form.barcode.label",
    defaultMessage: "Barcode",
    description: "Field",
  },
  category: {
    id: "inventory.item.form.category.label",
    defaultMessage: "Category",
    description: "Field",
  },
  noCategory: {
    id: "inventory.item.form.category.none",
    defaultMessage: "No category",
    description: "Category option",
  },
  purchasing: {
    id: "inventory.item.form.purchasing",
    defaultMessage: "Purchasing",
    description: "Section: cost, purchase account and tax code",
  },
  purchasePrice: {
    id: "inventory.item.form.purchasePrice.label",
    defaultMessage: "Cost",
    description: "Field: the base cost",
  },
  purchaseAccount: {
    id: "inventory.item.form.purchaseAccount.label",
    defaultMessage: "Purchase account",
    description: "Field",
  },
  purchaseTax: {
    id: "inventory.item.form.purchaseTax.label",
    defaultMessage: "Purchase tax code",
    description: "Field",
  },
  isPurchased: {
    id: "inventory.item.form.isPurchased.label",
    defaultMessage: "I buy this item",
    description: "Checkbox: offered on purchase documents",
  },
  accounts: {
    id: "inventory.item.form.accounts",
    defaultMessage: "Accounts",
    description: "Section: sales, inventory and COGS accounts",
  },
  salesAccount: {
    id: "inventory.item.form.salesAccount.label",
    defaultMessage: "Sales account",
    description: "Field",
  },
  inventoryAccount: {
    id: "inventory.item.form.inventoryAccount.label",
    defaultMessage: "Inventory account",
    description: "Field (tracked stock only)",
  },
  cogsAccount: {
    id: "inventory.item.form.cogsAccount.label",
    defaultMessage: "Cost of goods sold account",
    description: "Field (tracked stock only)",
  },
  isSold: {
    id: "inventory.item.form.isSold.label",
    defaultMessage: "I sell this item",
    description: "Checkbox: offered on sales documents",
  },
  more: {
    id: "inventory.item.form.more",
    defaultMessage: "Description",
    description: "Section: the line description",
  },
  description: {
    id: "inventory.item.form.description.label",
    defaultMessage: "Description on lines",
    description: "Field: the default line description (else the name)",
  },
  previewTitle: {
    id: "inventory.item.form.preview.title",
    defaultMessage: "Accounts for tracked stock",
    description: "Heading of the account preview card",
  },
  previewCreate: {
    id: "inventory.item.form.preview.create",
    defaultMessage: "Saving creates these accounts:",
    description: "Account preview: accounts that will be created",
  },
  previewExisting: {
    id: "inventory.item.form.preview.existing",
    defaultMessage: "This item will use these accounts:",
    description: "Account preview: accounts that exist",
  },
  previewRow: {
    id: "inventory.item.form.preview.row",
    defaultMessage: "{code} {name}",
    description: "An account of the preview",
  },
  previewRole: {
    id: "inventory.item.form.preview.role",
    defaultMessage:
      "{role, select, inventory {Inventory asset} cogs {Cost of goods sold} other {Account}}",
    description: "What the previewed account is for",
  },
  previewNew: {
    id: "inventory.item.form.preview.new",
    defaultMessage: "New · GIFI {gifi}",
    description: "Badge of an account that will be created",
  },
  previewEdit: {
    id: "inventory.item.form.preview.edit",
    defaultMessage: "Choose other accounts under Accounts.",
    description: "Hint of the account preview",
  },
  save: { id: "inventory.item.form.save", defaultMessage: "Save item", description: "Button" },
  saving: { id: "inventory.item.form.saving", defaultMessage: "Saving…", description: "Button" },
  cancel: { id: "inventory.item.form.cancel", defaultMessage: "Cancel", description: "Button" },
  saved: { id: "inventory.item.form.saved", defaultMessage: "Item saved.", description: "Notice" },
  archive: { id: "inventory.item.form.archive", defaultMessage: "Archive", description: "Button" },
  restore: {
    id: "inventory.item.form.restore",
    defaultMessage: "Make active again",
    description: "Button",
  },
  archivedNotice: {
    id: "inventory.item.form.archivedNotice",
    defaultMessage: "This item is archived: it's hidden from pickers and kept on every document.",
    description: "Notice on an archived item",
  },
  failed: {
    id: "inventory.item.form.failed",
    defaultMessage: "The item couldn't be saved. Review the fields marked and try again.",
    description: "Error summary",
  },
  loadFailed: {
    id: "inventory.item.form.loadFailed",
    defaultMessage: "The item couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "inventory.item.form.retry", defaultMessage: "Try again", description: "Button" },
  keyboardHint: {
    id: "inventory.item.form.keyboardHint",
    defaultMessage: "Ctrl+Enter saves, Esc cancels.",
    description: "Keyboard hint of the editor",
  },
  noAccounts: {
    id: "inventory.item.form.noAccounts",
    defaultMessage: "No matching accounts",
    description: "Account picker: nothing matches",
  },
  choose: {
    id: "inventory.item.form.choose",
    defaultMessage: "Choose…",
    description: "Placeholder of a picker",
  },
});
