import { defineMessages } from "@/i18n";

/** The invoices list (D-06-T10): its tabs — the invoice statuses and Credit notes. */
export const ilm = defineMessages({
  title: { id: "sales.invoiceList.title", defaultMessage: "Invoices", description: "Heading" },
  addInvoice: {
    id: "sales.invoiceList.addInvoice",
    defaultMessage: "New invoice",
    description: "Link to a new invoice",
  },
  addCreditNote: {
    id: "sales.invoiceList.addCreditNote",
    defaultMessage: "New credit note",
    description: "Link to a new credit note",
  },
  tabs: {
    id: "sales.invoiceList.tabs",
    defaultMessage: "Invoices by status, and credit notes",
    description: "Accessible name of the list's tabs",
  },
  tab: {
    id: "sales.invoiceList.tab",
    defaultMessage:
      "{tab, select, all {All} draft {Draft} awaiting_approval {Awaiting approval} awaiting_payment {Awaiting payment} paid {Paid} void {Void} credit_notes {Credit notes} other {Other}} ({count})",
    description: "A tab of the invoices list with how many documents it lists",
  },
  tabGated: {
    id: "sales.invoiceList.tabGated",
    defaultMessage: "Credit notes",
    description: "The Credit notes tab when the package doesn't include credit notes (no count)",
  },
  search: {
    id: "sales.invoiceList.search",
    defaultMessage: "Search number, reference, customer or amount",
    description: "Search field",
  },
  failed: {
    id: "sales.invoiceList.failed",
    defaultMessage: "The list couldn't load.",
    description: "List error",
  },
  retry: { id: "sales.invoiceList.retry", defaultMessage: "Try again", description: "Button" },
  emptyTitle: {
    id: "sales.invoiceList.emptyTitle",
    defaultMessage: "No invoices here",
    description: "Empty tab title",
  },
  emptyBody: {
    id: "sales.invoiceList.emptyBody",
    defaultMessage: "Invoices with this status show here. Create one with New invoice.",
    description: "Empty tab body",
  },
  caption: {
    id: "sales.invoiceList.caption",
    defaultMessage: "Invoices",
    description: "Caption of the invoices table (read by screen readers)",
  },
  number: { id: "sales.invoiceList.number", defaultMessage: "Number", description: "Column" },
  customer: { id: "sales.invoiceList.customer", defaultMessage: "Customer", description: "Column" },
  date: { id: "sales.invoiceList.date", defaultMessage: "Date", description: "Column" },
  dueDate: { id: "sales.invoiceList.dueDate", defaultMessage: "Due date", description: "Column" },
  total: { id: "sales.invoiceList.total", defaultMessage: "Total", description: "Column" },
  due: { id: "sales.invoiceList.due", defaultMessage: "Amount due", description: "Column" },
  status: { id: "sales.invoiceList.status", defaultMessage: "Status", description: "Column" },
  draft: {
    id: "sales.invoiceList.draft",
    defaultMessage: "Draft",
    description: "Number cell of a draft (no number before approval)",
  },
});
