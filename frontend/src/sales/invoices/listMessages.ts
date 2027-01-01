import { defineMessages } from "@/i18n";

/** The invoices list (D-06-T10, D-09-T08/T09): its tabs — the invoice statuses, Overdue and
 * Credit notes — the grid, the "Show voided" toggle, saved views and the bulk bar. */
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
      "{tab, select, all {All} draft {Draft} awaiting_approval {Awaiting approval} awaiting_payment {Awaiting payment} overdue {Overdue} paid {Paid} void {Void} credit_notes {Credit notes} other {Other}} ({count})",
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
  owed: {
    id: "sales.invoiceList.owed",
    defaultMessage: "Owed to you",
    description: "Figure above the list: everything customers owe",
  },
  overdueTotal: {
    id: "sales.invoiceList.overdueTotal",
    defaultMessage: "Overdue",
    description: "Figure above the list: the part that is past its due date",
  },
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
  reference: {
    id: "sales.invoiceList.reference",
    defaultMessage: "Reference",
    description: "Column",
  },
  overviewLink: {
    id: "sales.invoiceList.overviewLink",
    defaultMessage: "Sales overview",
    description: "Link back to the overview",
  },
  showVoided: {
    id: "sales.invoiceList.showVoided",
    defaultMessage: "Show voided",
    description: "Toggle: the All tab lists voided invoices too",
  },
  overdueBadge: {
    id: "sales.invoiceList.overdueBadge",
    defaultMessage: "Overdue",
    description: "Badge on a row whose due date has passed with money still owed",
  },
  noResults: {
    id: "sales.invoiceList.noResults",
    defaultMessage: "No invoice matches your search",
    description: "Search without result",
  },
  results: {
    id: "sales.invoiceList.results",
    defaultMessage: "{shown, plural, one {# invoice} other {# invoices}} of {total}",
    description: "Grid live region",
  },
  loading: {
    id: "sales.invoiceList.loading",
    defaultMessage: "Loading invoices…",
    description: "Grid loading",
  },
  previous: {
    id: "sales.invoiceList.previous",
    defaultMessage: "Previous page",
    description: "Pager",
  },
  next: { id: "sales.invoiceList.next", defaultMessage: "Next page", description: "Pager" },
  pageOf: {
    id: "sales.invoiceList.pageOf",
    defaultMessage: "Page {page} of {pages}",
    description: "Pager",
  },
  savedViews: {
    id: "sales.invoiceList.savedViews",
    defaultMessage: "Saved views",
    description: "Accessible name of the saved view chips",
  },
  saveView: {
    id: "sales.invoiceList.saveView",
    defaultMessage: "Save view",
    description: "Button: name the list's current tab, search, columns and sort",
  },
  viewName: {
    id: "sales.invoiceList.viewName",
    defaultMessage: "View name",
    description: "Field: the name of a saved view",
  },
  saveViewConfirm: {
    id: "sales.invoiceList.saveViewConfirm",
    defaultMessage: "Save",
    description: "Button: save the named view",
  },
  cancel: { id: "sales.invoiceList.cancel", defaultMessage: "Cancel", description: "Button" },
  updateView: {
    id: "sales.invoiceList.updateView",
    defaultMessage: "Update {name}",
    description: "Button: overwrite the applied saved view with the list's current state",
  },
  deleteView: {
    id: "sales.invoiceList.deleteView",
    defaultMessage: "Delete {name}",
    description: "Button: delete the applied saved view",
  },
  viewNotSaved: {
    id: "sales.invoiceList.viewNotSaved",
    defaultMessage: "The view couldn't be saved. Choose another name and try again.",
    description: "Error under the view name field",
  },
  keyboardHint: {
    id: "sales.invoiceList.keyboardHint",
    defaultMessage:
      "Keyboard: J and K move between rows, X selects a row, Shift+X selects every row up to it.",
    description: "Hint under the invoices grid",
  },
  bulkAction: {
    id: "sales.invoiceList.bulkAction",
    defaultMessage:
      "{action, select, approve {Approve} send {Send} statements {Send statements} export {Export} print {Print} other {Run}}",
    description: "Bulk bar button",
  },
  bulkLabel: {
    id: "sales.invoiceList.bulkLabel",
    defaultMessage:
      "{action, select, approve {Approve} send {Send} statements {Send statements for} export {Export} print {Print} other {Run}} {count, plural, one {# selected invoice} other {# selected invoices}}",
    description: "Accessible name of a bulk bar button",
  },
  bulkPanel: {
    id: "sales.invoiceList.bulkPanel",
    defaultMessage: "Bulk action",
    description: "Accessible name of the bulk action's progress panel",
  },
  bulkRunning: {
    id: "sales.invoiceList.bulkRunning",
    defaultMessage:
      "{action, select, approve {Approving} send {Sending} statements {Sending statements} export {Exporting} print {Preparing to print} other {Working}}: {done} of {total} done…",
    description: "Progress of a bulk action",
  },
  bulkDone: {
    id: "sales.invoiceList.bulkDone",
    defaultMessage:
      "{action, select, approve {Approve} send {Send} statements {Send statements} export {Export} print {Print} other {Bulk action}} finished: {succeeded} done, {skipped} skipped, {failed} failed.",
    description: "Result of a bulk action",
  },
  bulkFile: {
    id: "sales.invoiceList.bulkFile",
    defaultMessage:
      "{action, select, export {Download the CSV} print {Open the PDF to print} other {Download the file}}",
    description: "Link to the bulk action's file",
  },
  bulkProblem: {
    id: "sales.invoiceList.bulkProblem",
    defaultMessage: "{label}: {message}",
    description: "A row of the bulk action that was skipped or failed: invoice or customer, why",
  },
  bulkResults: {
    id: "sales.invoiceList.bulkResults",
    defaultMessage: "Download every row's result (CSV)",
    description: "Link to the bulk action's per-row results",
  },
  bulkDismiss: {
    id: "sales.invoiceList.bulkDismiss",
    defaultMessage: "Close",
    description: "Button: hide the bulk action's result",
  },
  bulkRefused: {
    id: "sales.invoiceList.bulkRefused",
    defaultMessage: "The bulk action couldn't start.",
    description: "Error: the bulk action was refused",
  },
  draft: {
    id: "sales.invoiceList.draft",
    defaultMessage: "Draft",
    description: "Number cell of a draft (no number before approval)",
  },
});
