import { defineMessages } from "@/i18n";

/** The price lists screen (H-01-T19). */
export const plm = defineMessages({
  title: { id: "inventory.priceList.title", defaultMessage: "Price lists", description: "Heading" },
  lists: {
    id: "inventory.priceList.lists",
    defaultMessage: "Price lists",
    description: "Accessible name of the price lists",
  },
  listButton: {
    id: "inventory.priceList.listButton",
    defaultMessage: "{name} · {currency} · {items, plural, one {# price} other {# prices}}",
    description: "A price list in the side list",
  },
  defaultBadge: {
    id: "inventory.priceList.defaultBadge",
    defaultMessage: "Default",
    description: "Badge of the default price list",
  },
  newList: {
    id: "inventory.priceList.newList",
    defaultMessage: "New price list",
    description: "Heading of the new list form",
  },
  name: { id: "inventory.priceList.name", defaultMessage: "Name", description: "Field" },
  currency: {
    id: "inventory.priceList.currency",
    defaultMessage: "Currency",
    description: "Field",
  },
  create: { id: "inventory.priceList.create", defaultMessage: "Add list", description: "Button" },
  makeDefault: {
    id: "inventory.priceList.makeDefault",
    defaultMessage: "Make it the default list",
    description: "Button",
  },
  none: {
    id: "inventory.priceList.none",
    defaultMessage: "No price lists yet. Add one for wholesale or retail prices.",
    description: "Empty state",
  },
  choose: {
    id: "inventory.priceList.choose",
    defaultMessage: "Choose a price list to see its prices.",
    description: "Nothing selected",
  },
  prices: {
    id: "inventory.priceList.prices",
    defaultMessage: "Prices in {name}",
    description: "Heading of the list's prices",
  },
  item: { id: "inventory.priceList.item", defaultMessage: "Item", description: "Column / field" },
  minQty: {
    id: "inventory.priceList.minQty",
    defaultMessage: "From quantity",
    description: "Column / field: the quantity break",
  },
  price: {
    id: "inventory.priceList.price",
    defaultMessage: "Price",
    description: "Column / field",
  },
  validFrom: {
    id: "inventory.priceList.validFrom",
    defaultMessage: "From",
    description: "Column / field: first day the price applies",
  },
  validTo: {
    id: "inventory.priceList.validTo",
    defaultMessage: "Until",
    description: "Column / field: last day the price applies",
  },
  always: {
    id: "inventory.priceList.always",
    defaultMessage: "Any date",
    description: "No start or end date",
  },
  actions: { id: "inventory.priceList.actions", defaultMessage: "Actions", description: "Column" },
  remove: {
    id: "inventory.priceList.remove",
    defaultMessage: "Remove the price of {item}",
    description: "Accessible name of a row's remove button",
  },
  removeShort: {
    id: "inventory.priceList.removeShort",
    defaultMessage: "Remove",
    description: "Button",
  },
  noPrices: {
    id: "inventory.priceList.noPrices",
    defaultMessage: "No prices in this list yet.",
    description: "Empty table",
  },
  addPrice: {
    id: "inventory.priceList.addPrice",
    defaultMessage: "Add price",
    description: "Button",
  },
  chooseItem: {
    id: "inventory.priceList.chooseItem",
    defaultMessage: "Choose an item",
    description: "Item select placeholder",
  },
  bulkTitle: {
    id: "inventory.priceList.bulkTitle",
    defaultMessage: "Change every price by a percentage",
    description: "Heading of the bulk change",
  },
  percent: {
    id: "inventory.priceList.percent",
    defaultMessage: "Change by (%)",
    description: "Field: +5 or -10",
  },
  percentHint: {
    id: "inventory.priceList.percentHint",
    defaultMessage: "5 raises prices by 5 %, -10 lowers them. New prices are rounded to the cent.",
    description: "Hint of the percentage field",
  },
  preview: { id: "inventory.priceList.preview", defaultMessage: "Preview", description: "Button" },
  old: {
    id: "inventory.priceList.old",
    defaultMessage: "Now",
    description: "Column: current price",
  },
  new: { id: "inventory.priceList.new", defaultMessage: "New", description: "Column: new price" },
  apply: {
    id: "inventory.priceList.apply",
    defaultMessage: "Apply to {count, plural, one {# price} other {# prices}}",
    description: "Button: save the previewed prices",
  },
  applied: {
    id: "inventory.priceList.applied",
    defaultMessage:
      "{count, plural, one {# price} other {# prices}} changed. The change is in the audit log.",
    description: "Notice after applying",
  },
  discard: { id: "inventory.priceList.discard", defaultMessage: "Discard", description: "Button" },
  assignTitle: {
    id: "inventory.priceList.assignTitle",
    defaultMessage: "Customers on this list",
    description: "Heading of the assignment",
  },
  assignCount: {
    id: "inventory.priceList.assignCount",
    defaultMessage:
      "{count, plural, =0 {No customer buys from this list yet.} one {# customer buys from this list.} other {# customers buy from this list.}}",
    description: "How many customers are assigned",
  },
  customer: {
    id: "inventory.priceList.customer",
    defaultMessage: "Customer",
    description: "Field",
  },
  chooseCustomer: {
    id: "inventory.priceList.chooseCustomer",
    defaultMessage: "Choose a customer",
    description: "Customer select placeholder",
  },
  assign: { id: "inventory.priceList.assign", defaultMessage: "Assign", description: "Button" },
  assigned: {
    id: "inventory.priceList.assigned",
    defaultMessage: "{customer} now buys from {list}.",
    description: "Notice after assigning",
  },
  failed: {
    id: "inventory.priceList.failed",
    defaultMessage: "That didn't work: {reason}",
    description: "A refused change, with the server's reason",
  },
  failedPlain: {
    id: "inventory.priceList.failedPlain",
    defaultMessage: "That didn't work. Try again.",
    description: "A failed change without a reason",
  },
  itemsLink: {
    id: "inventory.priceList.itemsLink",
    defaultMessage: "All items",
    description: "Link to the items list",
  },
});
