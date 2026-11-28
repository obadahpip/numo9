import { defineMessages } from "@/i18n";

/** Supplier credits (E-03-T09): the editor, the apply panel and the refund form. */
export const scm = defineMessages({
  newTitle: {
    id: "purchases.supplierCredit.newTitle",
    defaultMessage: "New supplier credit",
    description: "Heading of the editor for a new supplier credit",
  },
  title: {
    id: "purchases.supplierCredit.title",
    defaultMessage: "Supplier credit {reference}",
    description: "Heading of a saved supplier credit (the supplier's credit note number)",
  },
  untitled: {
    id: "purchases.supplierCredit.untitled",
    defaultMessage: "Supplier credit",
    description: "Heading of a saved supplier credit without the supplier's number",
  },
  form: {
    id: "purchases.supplierCredit.form",
    defaultMessage: "Supplier credit details",
    description: "Name of the header fields group",
  },
  supplier: {
    id: "purchases.supplierCredit.supplier",
    defaultMessage: "Supplier",
    description: "Field",
  },
  chooseSupplier: {
    id: "purchases.supplierCredit.chooseSupplier",
    defaultMessage: "Choose a supplier",
    description: "Supplier placeholder",
  },
  date: { id: "purchases.supplierCredit.date", defaultMessage: "Date", description: "Field" },
  supplierReference: {
    id: "purchases.supplierCredit.supplierReference",
    defaultMessage: "Supplier's credit note number",
    description: "Field",
  },
  reference: {
    id: "purchases.supplierCredit.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  notes: { id: "purchases.supplierCredit.notes", defaultMessage: "Notes", description: "Field" },
  status: {
    id: "purchases.supplierCredit.status",
    defaultMessage:
      "{status, select, draft {Draft} approved {Approved} partially_applied {Partially applied} applied {Applied} other {Void}}",
    description: "Supplier credit status badge",
  },
  saveDraft: {
    id: "purchases.supplierCredit.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  approve: {
    id: "purchases.supplierCredit.approve",
    defaultMessage: "Approve",
    description: "Button: approve and post the credit",
  },
  busy: { id: "purchases.supplierCredit.busy", defaultMessage: "Working…", description: "Busy" },
  saved: {
    id: "purchases.supplierCredit.saved",
    defaultMessage: "Draft saved.",
    description: "Notice after saving",
  },
  approved: {
    id: "purchases.supplierCredit.approved",
    defaultMessage: "Approved: the expense and the input tax credits are reversed.",
    description: "Notice after approving",
  },
  failed: {
    id: "purchases.supplierCredit.failed",
    defaultMessage: "The supplier credit wasn't saved.",
    description: "Generic error",
  },
  loadFailed: {
    id: "purchases.supplierCredit.loadFailed",
    defaultMessage: "The supplier credit couldn't be loaded.",
    description: "Load error",
  },
  retry: {
    id: "purchases.supplierCredit.retry",
    defaultMessage: "Try again",
    description: "Button",
  },
  remaining: {
    id: "purchases.supplierCredit.remaining",
    defaultMessage: "Left to use: {amount}",
    description: "What the credit has left",
  },
  applyTitle: {
    id: "purchases.supplierCredit.applyTitle",
    defaultMessage: "Apply to bills",
    description: "Heading of the apply panel",
  },
  applyHint: {
    id: "purchases.supplierCredit.applyHint",
    defaultMessage:
      "Enter what to take off each bill — no more than it owes, and no more than the credit has left in total.",
    description: "Hint of the apply panel",
  },
  applyNone: {
    id: "purchases.supplierCredit.applyNone",
    defaultMessage: "This supplier has no bills awaiting payment.",
    description: "Apply panel without open bills",
  },
  applyBill: {
    id: "purchases.supplierCredit.applyBill",
    defaultMessage: "Bill",
    description: "Column",
  },
  applyDue: {
    id: "purchases.supplierCredit.applyDue",
    defaultMessage: "Due date",
    description: "Column",
  },
  applyOwed: {
    id: "purchases.supplierCredit.applyOwed",
    defaultMessage: "Amount due",
    description: "Column",
  },
  applyAmount: {
    id: "purchases.supplierCredit.applyAmount",
    defaultMessage: "Amount to apply",
    description: "Column",
  },
  applyAmountFor: {
    id: "purchases.supplierCredit.applyAmountFor",
    defaultMessage: "Amount to apply to {bill}",
    description: "Accessible name of an amount field",
  },
  applyTotal: {
    id: "purchases.supplierCredit.applyTotal",
    defaultMessage: "Total to apply: {amount}",
    description: "Sum of the amounts entered",
  },
  applyOverBill: {
    id: "purchases.supplierCredit.applyOverBill",
    defaultMessage: "{bill} owes only {owed}.",
    description: "An amount above the bill's balance",
  },
  applyOverCredit: {
    id: "purchases.supplierCredit.applyOverCredit",
    defaultMessage: "That is more than the {left} the credit has left.",
    description: "The total is above what the credit has left",
  },
  applyButton: {
    id: "purchases.supplierCredit.applyButton",
    defaultMessage: "Apply",
    description: "Button",
  },
  applied: {
    id: "purchases.supplierCredit.applied",
    defaultMessage: "Applied to {count, plural, one {# bill} other {# bills}}.",
    description: "Notice after applying",
  },
  applications: {
    id: "purchases.supplierCredit.applications",
    defaultMessage: "Applied to",
    description: "Heading of the list of applications",
  },
  refundTitle: {
    id: "purchases.supplierCredit.refundTitle",
    defaultMessage: "Record a refund",
    description: "Heading of the refund form: the supplier paid the credit back",
  },
  refundBank: {
    id: "purchases.supplierCredit.refundBank",
    defaultMessage: "Received into",
    description: "Bank account field",
  },
  chooseBank: {
    id: "purchases.supplierCredit.chooseBank",
    defaultMessage: "Choose a bank account",
    description: "Bank account placeholder",
  },
  refundDate: {
    id: "purchases.supplierCredit.refundDate",
    defaultMessage: "Date received",
    description: "Field",
  },
  refundAmount: {
    id: "purchases.supplierCredit.refundAmount",
    defaultMessage: "Amount",
    description: "Field",
  },
  refundReference: {
    id: "purchases.supplierCredit.refundReference",
    defaultMessage: "Reference",
    description: "Field",
  },
  refundButton: {
    id: "purchases.supplierCredit.refundButton",
    defaultMessage: "Record refund",
    description: "Button",
  },
  refunded: {
    id: "purchases.supplierCredit.refunded",
    defaultMessage: "Refund recorded.",
    description: "Notice after a refund",
  },
  refunds: {
    id: "purchases.supplierCredit.refunds",
    defaultMessage: "Refunds",
    description: "Heading of the list of refunds",
  },
  listTitle: {
    id: "purchases.supplierCredit.listTitle",
    defaultMessage: "Supplier credits",
    description: "Heading of the list",
  },
  add: {
    id: "purchases.supplierCredit.add",
    defaultMessage: "New supplier credit",
    description: "Link to a new credit",
  },
  listFailed: {
    id: "purchases.supplierCredit.listFailed",
    defaultMessage: "Supplier credits couldn't load.",
    description: "List error",
  },
  emptyTitle: {
    id: "purchases.supplierCredit.emptyTitle",
    defaultMessage: "No supplier credits yet",
    description: "Empty list title",
  },
  emptyBody: {
    id: "purchases.supplierCredit.emptyBody",
    defaultMessage:
      "When a supplier sends a credit note for a return or an overcharge, enter it here and apply it to their bills.",
    description: "Empty list body",
  },
  total: { id: "purchases.supplierCredit.total", defaultMessage: "Total", description: "Column" },
  left: { id: "purchases.supplierCredit.left", defaultMessage: "Left", description: "Column" },
  statusColumn: {
    id: "purchases.supplierCredit.statusColumn",
    defaultMessage: "Status",
    description: "Column",
  },
});
