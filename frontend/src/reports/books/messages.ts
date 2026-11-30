import { defineMessages } from "@/i18n";

/** Book Reconciliation screen (K-07-T19). */
export const bm = defineMessages({
  summary: {
    id: "reports.books.summary",
    defaultMessage: "From accounting net income to tax net income",
    description: "Heading of the book reconciliation summary card",
  },
  accountingNi: {
    id: "reports.books.accountingNi",
    defaultMessage: "Accounting NI",
    description: "Summary card: accounting book net income",
  },
  adjustments: {
    id: "reports.books.adjustments",
    defaultMessage: "Adjustments",
    description: "Summary card: net book-tax adjustments",
  },
  taxNi: {
    id: "reports.books.taxNi",
    defaultMessage: "Tax NI",
    description: "Summary card: tax book net income",
  },
  difference: {
    id: "reports.books.difference",
    defaultMessage: "Difference",
    description: "Summary card: what the adjustments don't explain (0.00 when reconciled)",
  },
  differenceOk: {
    id: "reports.books.differenceOk",
    defaultMessage: "{amount} ✓",
    description: "The difference when the books reconcile (0.00), with a check mark",
  },
  account: {
    id: "reports.books.account",
    defaultMessage: "{code} · {name}",
    description: "An account: its code and name",
  },
  reconciled: {
    id: "reports.books.reconciled",
    defaultMessage: "The books reconcile: every difference is explained.",
    description: "Summary card status when the difference is 0.00",
  },
  notReconciled: {
    id: "reports.books.notReconciled",
    defaultMessage:
      "{amount} isn't explained by accounting-only or tax-only entries. Ask your adviser to review the journals below.",
    description: "Summary card status when the books don't reconcile",
  },
  schedule: {
    id: "reports.books.schedule",
    defaultMessage: "Schedule 1 — net income for tax purposes",
    description: "Heading of the Schedule 1-style reconciliation",
  },
  additions: {
    id: "reports.books.additions",
    defaultMessage: "Add",
    description: "Schedule 1 section: amounts added to accounting net income",
  },
  deductions: {
    id: "reports.books.deductions",
    defaultMessage: "Deduct",
    description: "Schedule 1 section: amounts deducted from accounting net income",
  },
  none: {
    id: "reports.books.none",
    defaultMessage: "None",
    description: "Schedule 1 section without amounts",
  },
  line: {
    id: "reports.books.line",
    defaultMessage: "{label} (line {line})",
    description: "A Schedule 1 line: its name and line number",
  },
  byAccount: {
    id: "reports.books.byAccount",
    defaultMessage: "Differences by account",
    description: "Heading of the per-account drill-down",
  },
  noDifferences: {
    id: "reports.books.noDifferences",
    defaultMessage: "No differences between the books in this period.",
    description: "Empty state of the per-account list",
  },
  accountFigures: {
    id: "reports.books.accountFigures",
    defaultMessage:
      "Accounting {accounting} · accounting only {accountingOnly} · tax only {taxOnly} · tax {tax}",
    description: "One account's figures in the book reconciliation",
  },
  journals: {
    id: "reports.books.journals",
    defaultMessage: "Journals behind the difference",
    description: "Caption of an account's causing journals",
  },
  colJournal: {
    id: "reports.books.colJournal",
    defaultMessage: "Journal",
    description: "Column: journal number",
  },
  colDate: { id: "reports.books.colDate", defaultMessage: "Date", description: "Column: date" },
  colBook: { id: "reports.books.colBook", defaultMessage: "Book", description: "Column: book" },
  colCategory: {
    id: "reports.books.colCategory",
    defaultMessage: "Schedule 1 category",
    description: "Column: the tax adjustment category",
  },
  colAmount: {
    id: "reports.books.colAmount",
    defaultMessage: "Amount",
    description: "Column: amount (debit positive)",
  },
  bookName: {
    id: "reports.books.bookName",
    defaultMessage: "{book, select, accounting {Accounting only} tax {Tax only} other {{book}}}",
    description: "The book a causing journal's lines are in",
  },
  draftJournal: {
    id: "reports.books.draftJournal",
    defaultMessage: "Journal",
    description: "Link text of a journal without a number",
  },
  failed: {
    id: "reports.books.failed",
    defaultMessage: "The reconciliation couldn't be loaded. Try again in a moment.",
    description: "Error loading the book reconciliation",
  },
});
