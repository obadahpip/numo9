import { defineMessages } from "@/i18n";

/** Items on document lines (H-01-T20). */
export const ilnm = defineMessages({
  noItems: {
    id: "inventory.item.lines.noItems",
    defaultMessage: "No matching items",
    description: "Item picker on a line: nothing matches",
  },
  tracked: {
    id: "inventory.item.lines.typeTracked",
    defaultMessage: "Tracked",
    description: "Item picker badge: tracked stock",
  },
  untracked: {
    id: "inventory.item.lines.typeUntracked",
    defaultMessage: "Goods",
    description: "Item picker badge: untracked goods",
  },
  service: {
    id: "inventory.item.lines.typeService",
    defaultMessage: "Service",
    description: "Item picker badge: a service",
  },
  stockHint: {
    id: "inventory.item.lines.stockHint",
    defaultMessage: "Tracked stock: quantities move stock once approved",
    description: "Under a tracked item on a line",
  },
  priceSource: {
    id: "inventory.item.lines.priceSource",
    defaultMessage: "Price: {source}",
    description: "Under an item on a line: where its price came from (customer price, price list…)",
  },
});
