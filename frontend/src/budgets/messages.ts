import { defineMessages } from "@/i18n";

/** Budgets list and budget grid (K-04-T06). */
export const bm = defineMessages({
  title: { id: "budgets.list.title", defaultMessage: "Budgets", description: "Page title" },
  newBudget: {
    id: "budgets.list.new",
    defaultMessage: "New budget",
    description: "Button: create a budget",
  },
  showArchived: {
    id: "budgets.list.showArchived",
    defaultMessage: "Show archived",
    description: "Toggle: list archived budgets too",
  },
  empty: {
    id: "budgets.list.empty",
    defaultMessage: "No budgets yet",
    description: "Empty state title",
  },
  emptyBody: {
    id: "budgets.list.emptyBody",
    defaultMessage:
      "Plan revenue and expenses by month, then compare them with actuals in the Budget vs actual report.",
    description: "Empty state text",
  },
  loadFailed: {
    id: "budgets.list.loadFailed",
    defaultMessage: "The budgets couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "budgets.retry", defaultMessage: "Try again", description: "Button" },
  name: { id: "budgets.field.name", defaultMessage: "Name", description: "Field / column" },
  fiscalYear: {
    id: "budgets.field.fiscalYear",
    defaultMessage: "Fiscal year",
    description: "Field / column: the fiscal year, numbered by the year it ends in",
  },
  fiscalYearValue: {
    id: "budgets.field.fiscalYearValue",
    defaultMessage: "FY{year}",
    description: "A fiscal year, e.g. FY2026",
  },
  version: {
    id: "budgets.field.version",
    defaultMessage: "Version",
    description: "Field / column",
  },
  versionOriginal: {
    id: "budgets.version.original",
    defaultMessage: "Original",
    description: "Budget version",
  },
  versionRevised: {
    id: "budgets.version.revised",
    defaultMessage: "Revised",
    description: "Budget version",
  },
  book: { id: "budgets.field.book", defaultMessage: "Book", description: "Field / column" },
  bookAccounting: {
    id: "budgets.book.accounting",
    defaultMessage: "Accounting book",
    description: "Budget book (default)",
  },
  bookTax: { id: "budgets.book.tax", defaultMessage: "Tax book", description: "Budget book" },
  status: { id: "budgets.field.status", defaultMessage: "Status", description: "Field / column" },
  total: { id: "budgets.field.total", defaultMessage: "Total", description: "Column" },
  copyFrom: {
    id: "budgets.field.copyFrom",
    defaultMessage: "Start from",
    description: "Field: another budget whose amounts the new one starts with",
  },
  copyNone: {
    id: "budgets.field.copyNone",
    defaultMessage: "An empty budget",
    description: "Option of Start from",
  },
  create: { id: "budgets.create", defaultMessage: "Create", description: "Button" },
  cancel: { id: "budgets.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "budgets.close", defaultMessage: "Close", description: "Dialog close button" },
  saveFailed: {
    id: "budgets.saveFailed",
    defaultMessage: "It couldn't be saved. Try again.",
    description: "Generic save error",
  },
  // ---- grid ----
  back: { id: "budgets.grid.back", defaultMessage: "Budgets", description: "Breadcrumb link" },
  gridLabel: {
    id: "budgets.grid.label",
    defaultMessage: "Budget amounts by account and month",
    description: "Accessible name of the budget grid",
  },
  account: { id: "budgets.grid.account", defaultMessage: "Account", description: "Column" },
  project: { id: "budgets.grid.project", defaultMessage: "Project", description: "Column" },
  noProject: {
    id: "budgets.grid.noProject",
    defaultMessage: "All projects",
    description: "A row without a project: the whole account",
  },
  select: {
    id: "budgets.grid.select",
    defaultMessage: "Select {row}",
    description: "Checkbox of a grid row for the fill helpers",
  },
  cell: {
    id: "budgets.grid.cell",
    defaultMessage: "{column}, row {line}",
    description: "Accessible name of a cell, e.g. Jan 2026, row 3",
  },
  totals: { id: "budgets.grid.totals", defaultMessage: "Totals", description: "Footer row" },
  net: {
    id: "budgets.grid.net",
    defaultMessage: "Net (revenue − expenses)",
    description: "Footer row: revenue minus expenses per month",
  },
  keyboardHint: {
    id: "budgets.grid.keyboardHint",
    defaultMessage:
      "Tab moves to the next month, Enter and ↓ to the next row, ↑ back. Amounts like 1,000 or 1 000,50 are read.",
    description: "Keyboard help under the grid",
  },
  noRows: {
    id: "budgets.grid.noRows",
    defaultMessage: "No rows yet. Add the accounts you plan, then type the amounts.",
    description: "Empty grid",
  },
  addRows: { id: "budgets.grid.addRows", defaultMessage: "Add rows", description: "Button" },
  addRowsTitle: {
    id: "budgets.grid.addRowsTitle",
    defaultMessage: "Add rows",
    description: "Dialog title",
  },
  addRowsAccounts: {
    id: "budgets.grid.addRowsAccounts",
    defaultMessage: "Revenue and expense accounts",
    description: "Group of account checkboxes in the add rows dialog",
  },
  addRowsProject: {
    id: "budgets.grid.addRowsProject",
    defaultMessage: "For project",
    description: "Field of the add rows dialog",
  },
  add: { id: "budgets.grid.add", defaultMessage: "Add", description: "Button" },
  save: { id: "budgets.grid.save", defaultMessage: "Save", description: "Button" },
  saved: { id: "budgets.grid.saved", defaultMessage: "Saved", description: "Status after save" },
  unsaved: {
    id: "budgets.grid.unsaved",
    defaultMessage: "Unsaved changes",
    description: "Status while the grid has changes",
  },
  problems: {
    id: "budgets.grid.problems",
    defaultMessage: "Nothing was saved. Fix these rows:",
    description: "Heading of the refused rows",
  },
  locked: {
    id: "budgets.grid.locked",
    defaultMessage: "This budget is {status}: set it back to draft to change its amounts.",
    description: "Read-only notice",
  },
  approve: { id: "budgets.grid.approve", defaultMessage: "Approve", description: "Button" },
  reopen: {
    id: "budgets.grid.reopen",
    defaultMessage: "Back to draft",
    description: "Button: an approved or archived budget becomes a draft",
  },
  archive: { id: "budgets.grid.archive", defaultMessage: "Archive", description: "Button" },
  exportXlsx: {
    id: "budgets.grid.export",
    defaultMessage: "Export XLSX",
    description: "Link: download the budget as Excel",
  },
  importXlsx: {
    id: "budgets.grid.import",
    defaultMessage: "Import XLSX or CSV",
    description: "File input: import a budget file",
  },
  importChecked: {
    id: "budgets.grid.importChecked",
    defaultMessage: "{rows} rows, {lines} amounts, total {total}. Import replaces the grid.",
    description: "Dry-run result of an import",
  },
  importApply: {
    id: "budgets.grid.importApply",
    defaultMessage: "Import and replace",
    description: "Button: apply the checked import",
  },
  importProblem: {
    id: "budgets.grid.importProblem",
    defaultMessage: "File row {row}: {message}",
    description: "A problem of an imported file",
  },
  report: {
    id: "budgets.grid.report",
    defaultMessage: "Budget vs actual",
    description: "Link to the report for this budget",
  },
  codeName: {
    id: "budgets.codeName",
    defaultMessage: "{code} · {name}",
    description: "An account or project: its code and name",
  },
  // ---- fill helpers ----
  fillTitle: {
    id: "budgets.fill.title",
    defaultMessage: "Fill selected rows",
    description: "Heading of the fill helpers",
  },
  fillNothing: {
    id: "budgets.fill.nothing",
    defaultMessage: "Select rows first (the checkbox in each row).",
    description: "Hint when no row is selected",
  },
  fillCopy: {
    id: "budgets.fill.copy",
    defaultMessage: "Copy last year's actuals",
    description: "Fill helper",
  },
  fillPercent: {
    id: "budgets.fill.percent",
    defaultMessage: "Change by %",
    description: "Fill helper: raise or lower every month by a percentage",
  },
  fillPercentValue: {
    id: "budgets.fill.percentValue",
    defaultMessage: "Change in %",
    description: "Field of the % change",
  },
  fillEven: {
    id: "budgets.fill.even",
    defaultMessage: "Spread evenly",
    description: "Fill helper: an annual amount in equal months",
  },
  fillSeasonal: {
    id: "budgets.fill.seasonal",
    defaultMessage: "Spread by last year's pattern",
    description: "Fill helper",
  },
  fillTotal: {
    id: "budgets.fill.total",
    defaultMessage: "Annual amount (empty: the row's total)",
    description: "Field of the spread helpers",
  },
  fillPreview: {
    id: "budgets.fill.preview",
    defaultMessage: "{rows, plural, one {# row} other {# rows}} filled — not saved until you save.",
    description: "After a fill helper ran",
  },
  // ---- status chips ----
  statusDraft: { id: "budgets.status.draft", defaultMessage: "Draft", description: "Status" },
  statusApproved: {
    id: "budgets.status.approved",
    defaultMessage: "Approved",
    description: "Status",
  },
  statusArchived: {
    id: "budgets.status.archived",
    defaultMessage: "Archived",
    description: "Status",
  },
});

export const STATUS_MESSAGES = {
  draft: bm.statusDraft,
  approved: bm.statusApproved,
  archived: bm.statusArchived,
} as const;

export const VERSION_MESSAGES = {
  original: bm.versionOriginal,
  revised: bm.versionRevised,
} as const;

export const BOOK_MESSAGES = { accounting: bm.bookAccounting, tax: bm.bookTax } as const;
