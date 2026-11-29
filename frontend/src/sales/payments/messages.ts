import { defineMessages } from "@/i18n";

/** Payments received (D-05-T09): the Receive payment screen, the list and one payment. */
export const pm = defineMessages({
  listTitle: {
    id: "sales.payments.listTitle",
    defaultMessage: "Payments received",
    description: "Heading of the payments received list",
  },
  receive: {
    id: "sales.payments.receive",
    defaultMessage: "Receive payment",
    description: "Link to the Receive payment screen and its heading",
  },
  creditsLink: {
    id: "sales.payments.creditsLink",
    defaultMessage: "Customer credits",
    description: "Link from the payments list to the customer credits list",
  },
  listFailed: {
    id: "sales.payments.listFailed",
    defaultMessage: "The payments couldn't be loaded.",
    description: "Error state of the payments list",
  },
  retry: { id: "sales.payments.retry", defaultMessage: "Try again", description: "Button" },
  emptyTitle: {
    id: "sales.payments.emptyTitle",
    defaultMessage: "No payments received yet",
    description: "Empty payments list",
  },
  emptyBody: {
    id: "sales.payments.emptyBody",
    defaultMessage:
      "When a customer pays you, record it here and allocate it to the invoices it pays.",
    description: "Empty payments list",
  },
  form: {
    id: "sales.payments.form",
    defaultMessage: "Payment details",
    description: "Name of the Receive payment form",
  },
  customer: { id: "sales.payments.customer", defaultMessage: "Customer", description: "Field" },
  chooseCustomer: {
    id: "sales.payments.chooseCustomer",
    defaultMessage: "Choose a customer",
    description: "Customer placeholder",
  },
  date: { id: "sales.payments.date", defaultMessage: "Date received", description: "Field" },
  amount: {
    id: "sales.payments.amount",
    defaultMessage: "Amount received",
    description: "Field: the money the customer paid",
  },
  bank: {
    id: "sales.payments.bank",
    defaultMessage: "Deposited into",
    description: "Field: the bank account the payment went into",
  },
  chooseBank: {
    id: "sales.payments.chooseBank",
    defaultMessage: "Choose a bank account",
    description: "Bank account placeholder",
  },
  noBank: {
    id: "sales.payments.noBank",
    defaultMessage: "Add a bank account in Banking before recording payments.",
    description: "Shown when the organisation has no active bank account",
  },
  reference: {
    id: "sales.payments.reference",
    defaultMessage: "Reference",
    description: "Field: the cheque number, e-transfer reference…",
  },
  allocationTitle: {
    id: "sales.payments.allocationTitle",
    defaultMessage: "Invoices this payment pays",
    description: "Heading of the allocation table",
  },
  allocationHint: {
    id: "sales.payments.allocationHint",
    defaultMessage:
      "The payment goes to the oldest due invoices first. Change any amount to pay other invoices.",
    description: "Hint under the allocation table heading",
  },
  pickCustomerFirst: {
    id: "sales.payments.pickCustomerFirst",
    defaultMessage: "Choose a customer to see the invoices they owe.",
    description: "Allocation table before a customer is chosen",
  },
  noOpenInvoices: {
    id: "sales.payments.noOpenInvoices",
    defaultMessage: "This customer owes nothing right now: the payment is kept as a credit.",
    description: "Allocation table when the customer has no open invoice",
  },
  autoAllocate: {
    id: "sales.payments.autoAllocate",
    defaultMessage: "Auto-allocate",
    description: "Button: allocate the payment to the oldest due invoices first",
  },
  clear: {
    id: "sales.payments.clear",
    defaultMessage: "Clear amounts",
    description: "Button: empty every allocation amount",
  },
  colInvoice: { id: "sales.payments.colInvoice", defaultMessage: "Invoice", description: "Column" },
  colDate: { id: "sales.payments.colDate", defaultMessage: "Date", description: "Column" },
  colDue: { id: "sales.payments.colDue", defaultMessage: "Due", description: "Column" },
  colOwed: {
    id: "sales.payments.colOwed",
    defaultMessage: "Amount due",
    description: "Column: what the invoice still owes",
  },
  colAllocate: {
    id: "sales.payments.colAllocate",
    defaultMessage: "Payment",
    description: "Column: the part of the payment that goes to the invoice",
  },
  allocateFor: {
    id: "sales.payments.allocateFor",
    defaultMessage: "Payment for {invoice}",
    description: "Accessible name of an allocation amount field",
  },
  allocated: {
    id: "sales.payments.allocated",
    defaultMessage: "Allocated {amount}",
    description: "Running total of the allocations",
  },
  unallocated: {
    id: "sales.payments.unallocated",
    defaultMessage: "Unallocated {amount}",
    description: "Running amount of the payment no invoice takes",
  },
  overInvoice: {
    id: "sales.payments.overInvoice",
    defaultMessage: "{invoice} owes only {owed}: lower its payment.",
    description: "An allocation is more than the invoice owes",
  },
  overPayment: {
    id: "sales.payments.overPayment",
    defaultMessage:
      "The invoices add up to {over} more than the payment: lower an amount or raise the amount received.",
    description: "The allocations are more than the payment",
  },
  overpaymentNotice: {
    id: "sales.payments.overpaymentNotice",
    defaultMessage:
      "{customer} paid {extra} more than the invoices it pays. Numo9 keeps {extra} as a credit for {customer}: you can use it on a later invoice or refund it.",
    description: "Plain-language overpayment notice: the rest becomes a customer credit",
  },
  prepaymentNotice: {
    id: "sales.payments.prepaymentNotice",
    defaultMessage:
      "No invoice is paid, so Numo9 keeps all {extra} as a prepayment credit for {customer}: you can use it on a later invoice or refund it.",
    description: "Plain-language prepayment notice: nothing allocated, it all becomes a credit",
  },
  dateWarning: {
    id: "sales.payments.dateWarning",
    defaultMessage:
      "This payment is dated before invoice {invoice} ({date}). Verify the date received.",
    description: "Warning: the payment date is earlier than an invoice it pays",
  },
  save: {
    id: "sales.payments.save",
    defaultMessage: "Record payment",
    description: "Button: record and post the payment",
  },
  cancel: { id: "sales.payments.cancel", defaultMessage: "Cancel", description: "Link" },
  busy: { id: "sales.payments.busy", defaultMessage: "Working…", description: "Busy button" },
  failed: {
    id: "sales.payments.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Generic error",
  },
  title: {
    id: "sales.payments.title",
    defaultMessage: "Payment from {customer}",
    description: "Heading of one payment",
  },
  status: {
    id: "sales.payments.status",
    defaultMessage: "{status, select, posted {Posted} other {Void}}",
    description: "Payment status badge",
  },
  colCustomer: {
    id: "sales.payments.colCustomer",
    defaultMessage: "Customer",
    description: "Column",
  },
  colReference: {
    id: "sales.payments.colReference",
    defaultMessage: "Reference",
    description: "Column",
  },
  colBank: { id: "sales.payments.colBank", defaultMessage: "Bank account", description: "Column" },
  colAmount: { id: "sales.payments.colAmount", defaultMessage: "Amount", description: "Column" },
  colCredit: {
    id: "sales.payments.colCredit",
    defaultMessage: "Kept as credit",
    description: "Column: what the payment left as a customer credit",
  },
  colStatus: { id: "sales.payments.colStatus", defaultMessage: "Status", description: "Column" },
  allocationsTitle: {
    id: "sales.payments.allocationsTitle",
    defaultMessage: "Allocated to",
    description: "Heading of a payment's allocations",
  },
  removed: {
    id: "sales.payments.removed",
    defaultMessage: "Removed",
    description: "Badge of an allocation that was removed",
  },
  noAllocations: {
    id: "sales.payments.noAllocations",
    defaultMessage: "This payment isn't allocated to any invoice.",
    description: "A payment without allocations",
  },
  creditLeft: {
    id: "sales.payments.creditLeft",
    defaultMessage: "{amount} of this payment is kept as a credit for {customer}.",
    description: "What the payment left as a customer credit",
  },
  viewCredits: {
    id: "sales.payments.viewCredits",
    defaultMessage: "See customer credits",
    description: "Link to the customer credits list",
  },
  journal: {
    id: "sales.payments.journal",
    defaultMessage: "View journal",
    description: "Link to the payment's journal",
  },
  reconciled: {
    id: "sales.payments.reconciled",
    defaultMessage: "Reconciled with a {bank} statement line.",
    description: "A payment whose bank line is reconciled",
  },
  deleteTitle: {
    id: "sales.payments.deleteTitle",
    defaultMessage: "Delete this payment",
    description: "Heading of the delete form",
  },
  deleteHint: {
    id: "sales.payments.deleteHint",
    defaultMessage:
      "The payment is voided: its invoices owe the money again and its journal is reversed. A reconciled payment must be unreconciled first.",
    description: "What deleting a payment does",
  },
  deleteReason: {
    id: "sales.payments.deleteReason",
    defaultMessage: "Reason",
    description: "Field: why the payment is deleted",
  },
  deleteButton: {
    id: "sales.payments.deleteButton",
    defaultMessage: "Delete payment",
    description: "Button",
  },
  deleted: {
    id: "sales.payments.deleted",
    defaultMessage: "The payment was deleted (voided).",
    description: "Confirmation",
  },
  notFound: {
    id: "sales.payments.notFound",
    defaultMessage: "This payment couldn't be loaded.",
    description: "Error state of one payment",
  },
  // ---- Record payment from an invoice and the credit notice (D-05-T10) ----
  fromInvoice: {
    id: "sales.payments.fromInvoice",
    defaultMessage: "Recording a payment for invoice {invoice}.",
    description: "Receive payment opened from an invoice (prefilled)",
  },
  availableCredit: {
    id: "sales.payments.availableCredit",
    defaultMessage: "{customer} already has {amount} of unused credit.",
    description: "Notice: the customer has customer credits left",
  },
  availableCreditInvoice: {
    id: "sales.payments.availableCreditInvoice",
    defaultMessage:
      "{customer} already has {amount} of unused credit: you can apply it to this invoice instead of recording a new payment.",
    description: "Notice on Record payment from an invoice: the customer has credit left",
  },
  applyCredit: {
    id: "sales.payments.applyCredit",
    defaultMessage: "Apply credit",
    description: "Link to the customer's credits",
  },
  recordPayment: {
    id: "sales.payments.recordPayment",
    defaultMessage: "Record payment",
    description: "Link on an invoice: open Receive payment prefilled for this invoice",
  },
  invoicePanel: {
    id: "sales.payments.invoicePanel",
    defaultMessage: "Payment",
    description: "Name of the invoice's payment panel",
  },
  invoiceOwes: {
    id: "sales.payments.invoiceOwes",
    defaultMessage: "{amount} still owed on this invoice.",
    description: "The invoice's open balance on its payment panel",
  },
  discountBadge: {
    id: "sales.payments.discountBadge",
    defaultMessage: "Save {amount} if {pay} is paid now",
    description: "Badge on an open invoice: its early-payment discount (E-07-T10)",
  },
});
