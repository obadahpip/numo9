import { defineMessages } from "@/i18n";

/** Customer credits (D-05-T11): the list, the apply panel and the refund form. */
export const ccm = defineMessages({
  title: {
    id: "sales.customerCredits.title",
    defaultMessage: "Customer credits",
    description: "Heading of the customer credits list",
  },
  intro: {
    id: "sales.customerCredits.intro",
    defaultMessage:
      "Money customers paid you that no invoice used yet: overpayments and prepayments. Apply a credit to an invoice, or refund it.",
    description: "What the customer credits list shows",
  },
  payments: {
    id: "sales.customerCredits.payments",
    defaultMessage: "Payments received",
    description: "Link back to the payments list",
  },
  show: {
    id: "sales.customerCredits.show",
    defaultMessage: "Show",
    description: "Filter: which credits to list",
  },
  showOption: {
    id: "sales.customerCredits.showOption",
    defaultMessage: "{status, select, open {With credit left} used {Used up} other {All}}",
    description: "Options of the filter",
  },
  totalLeft: {
    id: "sales.customerCredits.totalLeft",
    defaultMessage: "Credit left: {amount}",
    description: "The total unused credit of the credits listed",
  },
  failed: {
    id: "sales.customerCredits.failed",
    defaultMessage: "The customer credits couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "sales.customerCredits.retry", defaultMessage: "Try again", description: "Button" },
  emptyTitle: {
    id: "sales.customerCredits.emptyTitle",
    defaultMessage: "No customer credits",
    description: "Empty list",
  },
  emptyBody: {
    id: "sales.customerCredits.emptyBody",
    defaultMessage:
      "When a customer pays more than they owe, or pays before you invoice, the extra shows up here.",
    description: "Empty list",
  },
  colCustomer: {
    id: "sales.customerCredits.colCustomer",
    defaultMessage: "Customer",
    description: "Column",
  },
  colSource: {
    id: "sales.customerCredits.colSource",
    defaultMessage: "From",
    description: "Column: overpayment, prepayment, revised invoice",
  },
  colDate: { id: "sales.customerCredits.colDate", defaultMessage: "Date", description: "Column" },
  colAmount: {
    id: "sales.customerCredits.colAmount",
    defaultMessage: "Amount",
    description: "Column",
  },
  colLeft: {
    id: "sales.customerCredits.colLeft",
    defaultMessage: "Left",
    description: "Column: what the credit has left",
  },
  colActions: {
    id: "sales.customerCredits.colActions",
    defaultMessage: "Actions",
    description: "Column",
  },
  source: {
    id: "sales.customerCredits.source",
    defaultMessage:
      "{source, select, overpayment {Overpayment} prepayment {Prepayment} other {Revised invoice}}",
    description: "Where a customer credit came from",
  },
  apply: {
    id: "sales.customerCredits.apply",
    defaultMessage: "Apply to invoices",
    description: "Button: open the apply panel of a credit",
  },
  refund: {
    id: "sales.customerCredits.refund",
    defaultMessage: "Refund",
    description: "Button: open the refund form of a credit",
  },
  applyTitle: {
    id: "sales.customerCredits.applyTitle",
    defaultMessage: "Apply {customer}'s credit",
    description: "Heading of the apply panel",
  },
  applyHint: {
    id: "sales.customerCredits.applyHint",
    defaultMessage:
      "Type how much of the credit goes to each invoice. Each invoice owes less by that amount.",
    description: "Hint of the apply panel",
  },
  applyNone: {
    id: "sales.customerCredits.applyNone",
    defaultMessage: "This customer has no invoice that owes money.",
    description: "The customer has no open invoice",
  },
  colInvoice: {
    id: "sales.customerCredits.colInvoice",
    defaultMessage: "Invoice",
    description: "Column",
  },
  colDue: { id: "sales.customerCredits.colDue", defaultMessage: "Due", description: "Column" },
  colOwed: {
    id: "sales.customerCredits.colOwed",
    defaultMessage: "Amount due",
    description: "Column",
  },
  colApply: {
    id: "sales.customerCredits.colApply",
    defaultMessage: "Apply",
    description: "Column: the part of the credit to apply",
  },
  applyFor: {
    id: "sales.customerCredits.applyFor",
    defaultMessage: "Credit to apply to {invoice}",
    description: "Accessible name of an apply amount field",
  },
  applyTotal: {
    id: "sales.customerCredits.applyTotal",
    defaultMessage: "To apply: {amount} of {left}",
    description: "Running total of the apply panel",
  },
  overInvoice: {
    id: "sales.customerCredits.overInvoice",
    defaultMessage: "{invoice} owes only {owed}.",
    description: "An amount is more than the invoice owes",
  },
  overCredit: {
    id: "sales.customerCredits.overCredit",
    defaultMessage: "That's more than the {left} the credit has left.",
    description: "The total is more than the credit has left",
  },
  applyButton: {
    id: "sales.customerCredits.applyButton",
    defaultMessage: "Apply credit",
    description: "Button",
  },
  applied: {
    id: "sales.customerCredits.applied",
    defaultMessage:
      "Applied {amount} to {count, plural, one {# invoice} other {# invoices}}: what they owe went down by that much.",
    description: "Confirmation after applying a credit",
  },
  refundTitle: {
    id: "sales.customerCredits.refundTitle",
    defaultMessage: "Refund {customer}'s credit",
    description: "Heading of the refund form",
  },
  refundHint: {
    id: "sales.customerCredits.refundHint",
    defaultMessage: "Record money you paid back to the customer from a bank account.",
    description: "Hint of the refund form",
  },
  refundBank: {
    id: "sales.customerCredits.refundBank",
    defaultMessage: "Paid from",
    description: "Field: the bank account the refund was paid from",
  },
  chooseBank: {
    id: "sales.customerCredits.chooseBank",
    defaultMessage: "Choose a bank account",
    description: "Placeholder",
  },
  refundDate: {
    id: "sales.customerCredits.refundDate",
    defaultMessage: "Date",
    description: "Field",
  },
  refundAmount: {
    id: "sales.customerCredits.refundAmount",
    defaultMessage: "Amount",
    description: "Field",
  },
  refundReference: {
    id: "sales.customerCredits.refundReference",
    defaultMessage: "Reference",
    description: "Field",
  },
  refundButton: {
    id: "sales.customerCredits.refundButton",
    defaultMessage: "Record refund",
    description: "Button",
  },
  refunded: {
    id: "sales.customerCredits.refunded",
    defaultMessage: "Refund of {amount} recorded.",
    description: "Confirmation",
  },
  busy: { id: "sales.customerCredits.busy", defaultMessage: "Working…", description: "Busy" },
  actionFailed: {
    id: "sales.customerCredits.actionFailed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic error",
  },
  close: { id: "sales.customerCredits.close", defaultMessage: "Close", description: "Button" },
});
