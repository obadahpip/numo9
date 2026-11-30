import { defineMessages } from "@/i18n";

/** Bulk edit of the items list (H-01-T22). */
export const ibm = defineMessages({
  action: {
    id: "inventory.item.bulk.action",
    defaultMessage: "Change",
    description: "Select: what to change",
  },
  actionOption: {
    id: "inventory.item.bulk.actionOption",
    defaultMessage:
      "{action, select, category {Category} tax_codes {Sales tax code} accounts {Sales account} archive {Archive} reactivate {Make active again} other {Other}}",
    description: "A bulk action",
  },
  value: { id: "inventory.item.bulk.value", defaultMessage: "New value", description: "Select" },
  none: {
    id: "inventory.item.bulk.none",
    defaultMessage: "None (clear it)",
    description: "Option: clear the field",
  },
  apply: {
    id: "inventory.item.bulk.apply",
    defaultMessage: "Apply to {count, plural, one {# item} other {# items}}",
    description: "Button",
  },
  running: {
    id: "inventory.item.bulk.running",
    defaultMessage: "Working on {count, plural, one {# item} other {# items}}…",
    description: "Job in progress",
  },
  done: {
    id: "inventory.item.bulk.done",
    defaultMessage:
      "{succeeded, number} changed · {skipped, number} already so · {failed, number} not changed",
    description: "Job result totals",
  },
  failedRow: {
    id: "inventory.item.bulk.failedRow",
    defaultMessage: "{item}: {reason}",
    description: "An item the bulk edit couldn't change",
  },
  refused: {
    id: "inventory.item.bulk.refused",
    defaultMessage: "The bulk edit didn't start: {reason}",
    description: "Start refused",
  },
  dismiss: { id: "inventory.item.bulk.dismiss", defaultMessage: "Close", description: "Button" },
});
