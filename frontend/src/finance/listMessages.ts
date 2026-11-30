import { defineMessages } from "@/i18n";

/** The loans list (FN-01-T13): status chips, filters, grid, empty state, saved views. */
export const llm = defineMessages({
  title: { id: "finance.loan.list.title", defaultMessage: "Loans", description: "Heading" },
  addLoan: {
    id: "finance.loan.list.addLoan",
    defaultMessage: "Add loan",
    description: "Link to a new loan (keyboard: N, or Alt+Shift+L anywhere)",
  },
  addExisting: {
    id: "finance.loan.list.addExisting",
    defaultMessage: "Add an existing loan",
    description: "Link to a new loan in existing-loan mode (a loan that started before Numo9)",
  },
  caption: {
    id: "finance.loan.list.caption",
    defaultMessage: "Loans",
    description: "Accessible name of the loans grid",
  },
  search: {
    id: "finance.loan.list.search",
    defaultMessage: "Search lender, reference or type",
    description: "Placeholder of the search box (keyboard: /)",
  },
  results: {
    id: "finance.loan.list.results",
    defaultMessage: "{shown, number} of {total, number} loans",
    description: "Live region: rows shown of the matching loans",
  },
  loading: {
    id: "finance.loan.list.loading",
    defaultMessage: "Loading loans…",
    description: "Live region while the list loads",
  },
  statuses: {
    id: "finance.loan.list.statuses",
    defaultMessage: "Loan status",
    description: "Accessible name of the status chips",
  },
  statusChip: {
    id: "finance.loan.list.statusChip",
    defaultMessage:
      "{status, select, all {All} draft {Draft} active {Active} paid_off {Paid off} refinanced {Refinanced} written_off {Written off} other {Other}} ({count, number})",
    description: "A status chip with how many loans have that status",
  },
  typeFilter: {
    id: "finance.loan.list.typeFilter",
    defaultMessage: "Type",
    description: "Label of the loan type filter",
  },
  anyType: {
    id: "finance.loan.list.anyType",
    defaultMessage: "Any type",
    description: "Type filter: every type",
  },
  directionFilter: {
    id: "finance.loan.list.directionFilter",
    defaultMessage: "Direction",
    description: "Label of the borrowed / lent filter",
  },
  anyDirection: {
    id: "finance.loan.list.anyDirection",
    defaultMessage: "Borrowed and lent",
    description: "Direction filter: both",
  },
  showArchived: {
    id: "finance.loan.list.showArchived",
    defaultMessage: "Show archived loans",
    description: "Checkbox: include archived loans",
  },
  loan: { id: "finance.loan.list.loan", defaultMessage: "Loan", description: "Column" },
  contact: {
    id: "finance.loan.list.contact",
    defaultMessage: "Lender or borrower",
    description: "Column",
  },
  type: { id: "finance.loan.list.type", defaultMessage: "Type", description: "Column" },
  rate: { id: "finance.loan.list.rate", defaultMessage: "Rate", description: "Column" },
  balance: { id: "finance.loan.list.balance", defaultMessage: "Balance", description: "Column" },
  nextPayment: {
    id: "finance.loan.list.nextPayment",
    defaultMessage: "Next payment",
    description: "Column",
  },
  status: { id: "finance.loan.list.status", defaultMessage: "Status", description: "Column" },
  noNextPayment: {
    id: "finance.loan.list.noNextPayment",
    defaultMessage: "No fixed payments",
    description: "Next payment of a revolving line or a demand loan",
  },
  archivedBadge: {
    id: "finance.loan.list.archivedBadge",
    defaultMessage: "Archived",
    description: "Badge of an archived loan",
  },
  lentBadge: {
    id: "finance.loan.list.lentBadge",
    defaultMessage: "Lent",
    description: "Badge of a loan the organisation lent (a receivable)",
  },
  emptyTitle: {
    id: "finance.loan.list.emptyTitle",
    defaultMessage: "No loans yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "finance.loan.list.emptyBody",
    defaultMessage:
      "Record a car, equipment or shareholder loan — Numo9 splits every payment into principal and interest for you.",
    description: "Empty state text (FN-01 card copy)",
  },
  noResults: {
    id: "finance.loan.list.noResults",
    defaultMessage: "No loans match these filters",
    description: "No row matches the search and filters",
  },
  failed: {
    id: "finance.loan.list.failed",
    defaultMessage: "The loans couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "finance.loan.list.retry", defaultMessage: "Try again", description: "Button" },
  more: { id: "finance.loan.list.more", defaultMessage: "Show more", description: "Button" },
  readOnly: {
    id: "finance.loan.list.readOnly",
    defaultMessage: "You can see the loans but not change them.",
    description: "Shown to people without finance.loans.manage",
  },
  keyboardHint: {
    id: "finance.loan.list.keyboardHint",
    defaultMessage: "/ search · J / K move · Enter opens · N adds a loan",
    description: "Keyboard shortcuts of the list",
  },
  viewNotSaved: {
    id: "finance.loan.list.viewNotSaved",
    defaultMessage: "The view couldn't be saved. Try another name.",
    description: "Saving a view failed",
  },
});
