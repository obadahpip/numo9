import { defineMessages } from "@/i18n";

/** Credit notes (D-06-T09, T10): the editor, its apply panel and refund form, the list. */
export const cnm = defineMessages({
  chip: {
    id: "sales.creditNote.chip",
    defaultMessage: "Credit note",
    description: "Red chip in the editor's header: this document is a credit note, not an invoice",
  },
  newTitle: {
    id: "sales.creditNote.newTitle",
    defaultMessage: "New credit note",
    description: "Heading of the editor for a new credit note",
  },
  title: {
    id: "sales.creditNote.title",
    defaultMessage: "Credit note {number}",
    description: "Heading of an approved credit note",
  },
  draftTitle: {
    id: "sales.creditNote.draftTitle",
    defaultMessage: "Draft credit note",
    description: "Heading of a saved draft (no number before approval)",
  },
  form: {
    id: "sales.creditNote.form",
    defaultMessage: "Credit note details",
    description: "Name of the header fields group",
  },
  customer: { id: "sales.creditNote.customer", defaultMessage: "Customer", description: "Field" },
  chooseCustomer: {
    id: "sales.creditNote.chooseCustomer",
    defaultMessage: "Choose a customer",
    description: "Customer placeholder",
  },
  date: {
    id: "sales.creditNote.date",
    defaultMessage: "Credit note date",
    description: "Field: its tax reverses in the period of this date",
  },
  reference: {
    id: "sales.creditNote.reference",
    defaultMessage: "Reference",
    description: "Field",
  },
  taxMode: { id: "sales.creditNote.taxMode", defaultMessage: "Amounts are", description: "Field" },
  taxExclusive: {
    id: "sales.creditNote.taxExclusive",
    defaultMessage: "Tax exclusive",
    description: "Tax mode",
  },
  taxInclusive: {
    id: "sales.creditNote.taxInclusive",
    defaultMessage: "Tax inclusive",
    description: "Tax mode",
  },
  taxNone: { id: "sales.creditNote.taxNone", defaultMessage: "No tax", description: "Tax mode" },
  notes: {
    id: "sales.creditNote.notes",
    defaultMessage: "Notes to the customer",
    description: "Field",
  },
  credits: {
    id: "sales.creditNote.credits",
    defaultMessage: "Credits invoice {number}",
    description: "Link to the invoice the credit note credits",
  },
  status: {
    id: "sales.creditNote.status",
    defaultMessage:
      "{status, select, draft {Draft} awaiting_approval {Awaiting approval} approved {Approved} partially_applied {Partially applied} applied {Applied} void {Void} other {Unknown}}",
    description: "Status of a credit note",
  },
  remaining: {
    id: "sales.creditNote.remaining",
    defaultMessage: "Left to use: {amount}",
    description: "What the credit note has left to apply or refund",
  },
  readOnly: {
    id: "sales.creditNote.readOnly",
    defaultMessage:
      "This credit note is approved: it can't be edited. Apply what it has left to invoices, or refund it.",
    description: "Notice on a posted credit note",
  },
  saveDraft: {
    id: "sales.creditNote.saveDraft",
    defaultMessage: "Save draft",
    description: "Button",
  },
  saved: { id: "sales.creditNote.saved", defaultMessage: "Draft saved.", description: "Notice" },
  approve: { id: "sales.creditNote.approve", defaultMessage: "Approve", description: "Button" },
  approveHint: {
    id: "sales.creditNote.approveHint",
    defaultMessage:
      "Approving numbers the credit note and posts it: revenue and sales tax are reversed, and accounts receivable is credited.",
    description: "Hint beside Approve",
  },
  approved: {
    id: "sales.creditNote.approved",
    defaultMessage: "Credit note {number} approved: revenue and sales tax are reversed.",
    description: "Notice after approval",
  },
  approveLate: {
    id: "sales.creditNote.approveLate",
    defaultMessage: "Approve as a late adjustment",
    description: "Button shown when the date is in a filed GST/HST period",
  },
  lateHint: {
    id: "sales.creditNote.lateHint",
    defaultMessage:
      "Approving it as a late adjustment keeps its date and reports the tax on the next GST/HST return you file.",
    description: "Hint of the late-adjustment button",
  },
  deleteDraft: {
    id: "sales.creditNote.deleteDraft",
    defaultMessage: "Delete draft",
    description: "Button",
  },
  pdf: { id: "sales.creditNote.pdf", defaultMessage: "PDF", description: "Link to the PDF" },
  busy: { id: "sales.creditNote.busy", defaultMessage: "Working…", description: "Busy" },
  failed: {
    id: "sales.creditNote.failed",
    defaultMessage: "The credit note wasn't saved. Review the fields shown and try again.",
    description: "Error",
  },
  loadFailed: {
    id: "sales.creditNote.loadFailed",
    defaultMessage: "The credit note couldn't load.",
    description: "Error",
  },
  retry: { id: "sales.creditNote.retry", defaultMessage: "Try again", description: "Button" },
  applyTitle: {
    id: "sales.creditNote.applyTitle",
    defaultMessage: "Apply to invoices",
    description: "Heading of the apply panel",
  },
  applyHint: {
    id: "sales.creditNote.applyHint",
    defaultMessage:
      "Enter what to take off each invoice — no more than it owes, and no more than the credit note has left in total.",
    description: "Hint of the apply panel",
  },
  applyNone: {
    id: "sales.creditNote.applyNone",
    defaultMessage: "This customer has no invoices awaiting payment.",
    description: "Apply panel without open invoices",
  },
  applyInvoice: {
    id: "sales.creditNote.applyInvoice",
    defaultMessage: "Invoice",
    description: "Column",
  },
  applyDue: { id: "sales.creditNote.applyDue", defaultMessage: "Due date", description: "Column" },
  applyOwed: {
    id: "sales.creditNote.applyOwed",
    defaultMessage: "Amount due",
    description: "Column",
  },
  applyAmount: {
    id: "sales.creditNote.applyAmount",
    defaultMessage: "Amount to apply",
    description: "Column",
  },
  applyAmountFor: {
    id: "sales.creditNote.applyAmountFor",
    defaultMessage: "Amount to apply to {invoice}",
    description: "Accessible name of an amount field",
  },
  applyTotal: {
    id: "sales.creditNote.applyTotal",
    defaultMessage: "Total to apply: {amount}",
    description: "Sum of the amounts entered",
  },
  applyOverInvoice: {
    id: "sales.creditNote.applyOverInvoice",
    defaultMessage: "{invoice} owes only {owed}.",
    description: "An amount above the invoice's balance",
  },
  applyOverCredit: {
    id: "sales.creditNote.applyOverCredit",
    defaultMessage: "That is more than the {left} the credit note has left.",
    description: "The total is above what the credit note has left",
  },
  applyButton: {
    id: "sales.creditNote.applyButton",
    defaultMessage: "Apply",
    description: "Button",
  },
  applied: {
    id: "sales.creditNote.applied",
    defaultMessage: "Applied to {count, plural, one {# invoice} other {# invoices}}.",
    description: "Notice after applying",
  },
  applyDone: {
    id: "sales.creditNote.applyDone",
    defaultMessage: "Applied: the credit note is used up.",
    description: "Notice when applying used everything the credit note had left",
  },
  applications: {
    id: "sales.creditNote.applications",
    defaultMessage: "Applied to",
    description: "Heading of the list of applications",
  },
  removed: {
    id: "sales.creditNote.removed",
    defaultMessage: "Removed",
    description: "An application that was removed",
  },
  refundTitle: {
    id: "sales.creditNote.refundTitle",
    defaultMessage: "Refund to the customer",
    description: "Heading of the refund form: the credit is paid back from a bank account",
  },
  refundBank: {
    id: "sales.creditNote.refundBank",
    defaultMessage: "Paid from",
    description: "Bank account field",
  },
  chooseBank: {
    id: "sales.creditNote.chooseBank",
    defaultMessage: "Choose a bank account",
    description: "Bank account placeholder",
  },
  refundDate: {
    id: "sales.creditNote.refundDate",
    defaultMessage: "Refund date",
    description: "Field",
  },
  refundAmount: {
    id: "sales.creditNote.refundAmount",
    defaultMessage: "Amount",
    description: "Field",
  },
  refundReference: {
    id: "sales.creditNote.refundReference",
    defaultMessage: "Reference",
    description: "Field",
  },
  refundButton: {
    id: "sales.creditNote.refundButton",
    defaultMessage: "Record refund",
    description: "Button",
  },
  refunded: {
    id: "sales.creditNote.refunded",
    defaultMessage: "Refund recorded.",
    description: "Notice after a refund",
  },
  refunds: {
    id: "sales.creditNote.refunds",
    defaultMessage: "Refunds",
    description: "Heading of the list of refunds",
  },
  creditInvoice: {
    id: "sales.creditNote.creditInvoice",
    defaultMessage: "Credit this invoice",
    description: "Button on a posted invoice: a draft credit note copying its current lines",
  },
  add: {
    id: "sales.creditNote.add",
    defaultMessage: "New credit note",
    description: "Link to a new credit note",
  },
  listFailed: {
    id: "sales.creditNote.listFailed",
    defaultMessage: "Credit notes couldn't load.",
    description: "List error",
  },
  emptyTitle: {
    id: "sales.creditNote.emptyTitle",
    defaultMessage: "No credit notes yet",
    description: "Empty list title",
  },
  emptyBody: {
    id: "sales.creditNote.emptyBody",
    defaultMessage:
      "Give a customer credit for a return or an overcharge: create a credit note, or open an approved invoice and choose Credit this invoice.",
    description: "Empty list body",
  },
  listCaption: {
    id: "sales.creditNote.listCaption",
    defaultMessage: "Credit notes",
    description: "Caption of the credit notes table (read by screen readers)",
  },
  number: { id: "sales.creditNote.number", defaultMessage: "Number", description: "Column" },
  invoiceColumn: {
    id: "sales.creditNote.invoiceColumn",
    defaultMessage: "Credits",
    description: "Column: the invoice credited",
  },
  total: { id: "sales.creditNote.total", defaultMessage: "Total", description: "Column" },
  left: { id: "sales.creditNote.left", defaultMessage: "Left", description: "Column" },
  statusColumn: {
    id: "sales.creditNote.statusColumn",
    defaultMessage: "Status",
    description: "Column",
  },
});
