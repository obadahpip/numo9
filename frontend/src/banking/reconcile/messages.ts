import { defineMessages } from "@/i18n";

/** Reconcile screen (F-05-T12, wireframe 61). */
export const rc = defineMessages({
  title: {
    id: "banking.reconcile.title",
    defaultMessage: "Reconcile {name}",
    description: "Page heading of the reconcile screen; name = the bank account",
  },
  back: {
    id: "banking.reconcile.back",
    defaultMessage: "Back to the account",
    description: "Link from the reconcile screen to the bank account page",
  },
  optionalRegion: {
    id: "banking.reconcile.optionalRegion",
    defaultMessage: "Reconciliation is optional",
    description: "Accessible name of the notice at the top of the reconcile screen",
  },
  optional: {
    id: "banking.reconcile.optional",
    defaultMessage:
      "Reconciliation is optional: it never blocks posting, reports, payroll or payments.",
    description: "Notice at the top of the reconcile screen (Xero gap 27)",
  },
  markNotReconciled: {
    id: "banking.reconcile.markNotReconciled",
    defaultMessage: "Mark account as not reconciled",
    description: "Button turning reconciliation off for the account; hides this screen",
  },
  progress: {
    id: "banking.reconcile.progress",
    defaultMessage: "{done} of {total} lines reconciled",
    description: "Progress bar label, e.g. 38 of 52 lines reconciled",
  },
  progressLabel: {
    id: "banking.reconcile.progressLabel",
    defaultMessage: "Reconciliation progress",
    description: "Accessible name of the progress bar",
  },
  report: {
    id: "banking.reconcile.report",
    defaultMessage: "Reconciliation report",
    description: "Link to the reconciliation report",
  },
  keyboardHelp: {
    id: "banking.reconcile.keyboardHelp",
    defaultMessage:
      "Keyboard: J / K next / previous line · Enter OK · 1–4 tabs · F Find & match · S Split · Ctrl+Z undo",
    description: "Keyboard shortcut summary under the progress bar",
  },
  lines: {
    id: "banking.reconcile.lines",
    defaultMessage: "Statement lines to reconcile",
    description: "Accessible name of the left pane (list of statement lines)",
  },
  lineLabel: {
    id: "banking.reconcile.lineLabel",
    defaultMessage: "{date} · {description} · {amount}",
    description: "Accessible name of one statement line in the left pane",
  },
  reference: {
    id: "banking.reconcile.reference",
    defaultMessage: "Ref {reference}",
    description: "Reference of a statement line",
  },
  loading: {
    id: "banking.reconcile.loading",
    defaultMessage: "Loading the statement lines…",
    description: "Loading state of the reconcile screen",
  },
  loadFailed: {
    id: "banking.reconcile.loadFailed",
    defaultMessage: "The statement lines couldn't be loaded.",
    description: "Error state of the reconcile screen",
  },
  loadFailedBody: {
    id: "banking.reconcile.loadFailedBody",
    defaultMessage: "Verify your connection and try again. Nothing else is blocked.",
    description: "Error state body",
  },
  retry: { id: "banking.reconcile.retry", defaultMessage: "Try again", description: "Button" },
  disabledTitle: {
    id: "banking.reconcile.disabledTitle",
    defaultMessage: "This account isn't reconciled",
    description: "Shown instead of the reconcile screen when reconciliation is off",
  },
  disabledBody: {
    id: "banking.reconcile.disabledBody",
    defaultMessage:
      "Reconciliation is off for this account. Nothing depends on it; turn it on from the account page under Reconciliation settings.",
    description: "Body when reconciliation is off for the account",
  },
  doneTitle: {
    id: "banking.reconcile.doneTitle",
    defaultMessage: "Every statement line is reconciled",
    description: "Empty state when nothing is left to reconcile",
  },
  doneBody: {
    id: "banking.reconcile.doneBody",
    defaultMessage: "Import a newer statement to carry on, or open the reconciliation report.",
    description: "Empty state body when nothing is left to reconcile",
  },
  tabs: {
    id: "banking.reconcile.tabs",
    defaultMessage: "How to reconcile the line",
    description: "Accessible name of the tabs of the right pane",
  },
  tabMatch: { id: "banking.reconcile.tabMatch", defaultMessage: "Match", description: "Tab" },
  tabCreate: { id: "banking.reconcile.tabCreate", defaultMessage: "Create", description: "Tab" },
  tabFind: { id: "banking.reconcile.tabFind", defaultMessage: "Find & match", description: "Tab" },
  tabSplit: { id: "banking.reconcile.tabSplit", defaultMessage: "Split", description: "Tab" },
  ok: {
    id: "banking.reconcile.ok",
    defaultMessage: "OK (Enter)",
    description: "Button confirming the chosen match; Enter does the same",
  },
  suggestions: {
    id: "banking.reconcile.suggestions",
    defaultMessage: "Suggested matches",
    description: "Accessible name of the list of suggested matches",
  },
  loadingSuggestions: {
    id: "banking.reconcile.loadingSuggestions",
    defaultMessage: "Looking for matches…",
    description: "While the suggestions load",
  },
  noSuggestions: {
    id: "banking.reconcile.noSuggestions",
    defaultMessage:
      "No suggested match. Create the transaction, find it with Find & match, or split the line.",
    description: "When there is no suggestion for the line",
  },
  suggestionLedger: {
    id: "banking.reconcile.suggestionLedger",
    defaultMessage: "{journal} · {description}",
    description: "A suggested ledger transaction: journal number and description",
  },
  suggestionInvoice: {
    id: "banking.reconcile.suggestionInvoice",
    defaultMessage: "Payment {number} · {contact}",
    description: "A suggested open invoice the deposit pays",
  },
  suggestionMeta: {
    id: "banking.reconcile.suggestionMeta",
    defaultMessage: "{date} · {amount}",
    description: "Date and amount under a suggestion",
  },
  score: {
    id: "banking.reconcile.score",
    defaultMessage: "{score} % match",
    description: "Confidence chip of a suggestion",
  },
  chipRule: {
    id: "banking.reconcile.chipRule",
    defaultMessage: "Rule",
    description: "Chip: the line was coded by a bank rule",
  },
  chipExact: {
    id: "banking.reconcile.chipExact",
    defaultMessage: "Exact total",
    description: "Chip: the amounts are equal to the cent",
  },
  chipTransfer: {
    id: "banking.reconcile.chipTransfer",
    defaultMessage: "Transfer",
    description: "Chip: the suggestion is a side of a transfer between accounts",
  },
  codedOption: {
    id: "banking.reconcile.codedOption",
    defaultMessage: "Post the line's coding",
    description: "Suggestion: create the transaction from the coding a bank rule left on the line",
  },
  codedOptionHelp: {
    id: "banking.reconcile.codedOptionHelp",
    defaultMessage: "The line is coded by a bank rule; OK posts it and matches it.",
    description: "Help under the coded-line suggestion",
  },
  matched: {
    id: "banking.reconcile.matched",
    defaultMessage: "Matched to {target}",
    description: "Snackbar after a match; target = journal or invoice number",
  },
  matchedLine: {
    id: "banking.reconcile.matchedLine",
    defaultMessage: "Line reconciled",
    description: "Snackbar after a match with no single target to name",
  },
  undo: {
    id: "banking.reconcile.undo",
    defaultMessage: "Undo (Ctrl+Z)",
    description: "Undo action of the match snackbar",
  },
  undoAlt: {
    id: "banking.reconcile.undoAlt",
    defaultMessage: "Undo the match with Ctrl+Z, or unreconcile it later from the report",
    description: "Screen-reader text of the Undo action",
  },
  undoneReason: {
    id: "banking.reconcile.undoneReason",
    defaultMessage: "Undone",
    description: "Reason recorded in the audit trail when a match is undone from the snackbar",
  },
  undone: {
    id: "banking.reconcile.undone",
    defaultMessage: "Match undone",
    description: "Snackbar after Undo",
  },
  undoFailed: {
    id: "banking.reconcile.undoFailed",
    defaultMessage: "The match couldn't be undone: {detail}",
    description: "Snackbar when Undo is refused",
  },
  toastRegion: {
    id: "banking.reconcile.toastRegion",
    defaultMessage: "Notifications ({hotkey})",
    description: "Name of the snackbar region",
  },
  close: { id: "banking.reconcile.close", defaultMessage: "Close", description: "Close button" },
  refusedDifference: {
    id: "banking.reconcile.refusedDifference",
    defaultMessage: "The amounts differ by {difference}: they must be equal to the cent.",
    description: "Refusal when the two sides of a match don't total the same",
  },
  refusedBill: {
    id: "banking.reconcile.refusedBill",
    defaultMessage:
      "Bills can't be paid from reconciliation yet. Record the bill payment first, then match the line to it.",
    description: "Refusal when matching a bill before bill payments exist",
  },
  refusedDisabled: {
    id: "banking.reconcile.refusedDisabled",
    defaultMessage: "Reconciliation is off for this account.",
    description: "Refusal when reconciliation was turned off meanwhile",
  },
  refusedGeneric: {
    id: "banking.reconcile.refusedGeneric",
    defaultMessage: "That didn't work. Try again.",
    description: "Refusal without a message from the server",
  },
  createIntro: {
    id: "banking.reconcile.createIntro",
    defaultMessage: "Record the transaction this line is; it is matched as soon as it is saved.",
    description: "Text of the Create tab",
  },
  createMode: {
    id: "banking.reconcile.createMode",
    defaultMessage: "Create as",
    description: "Label of the choice of what to create",
  },
  modeCoding: {
    id: "banking.reconcile.modeCoding",
    defaultMessage: "{kind, select, spend {Spend money} other {Receive money}}",
    description: "Create option: a spend (money out) or receive (money in)",
  },
  modeTransfer: {
    id: "banking.reconcile.modeTransfer",
    defaultMessage: "Transfer",
    description: "Create option: a transfer to or from another bank account",
  },
  modeRule: {
    id: "banking.reconcile.modeRule",
    defaultMessage: "Bank rule",
    description: "Create option: code the line with a bank rule",
  },
  modeCoded: {
    id: "banking.reconcile.modeCoded",
    defaultMessage: "The line's coding (rule)",
    description: "Create option: post the coding a rule left on the line",
  },
  account: { id: "banking.reconcile.account", defaultMessage: "Account", description: "Field" },
  chooseAccount: {
    id: "banking.reconcile.chooseAccount",
    defaultMessage: "Choose an account",
    description: "Placeholder of the account picker",
  },
  description: {
    id: "banking.reconcile.description",
    defaultMessage: "Description",
    description: "Field",
  },
  tax: { id: "banking.reconcile.tax", defaultMessage: "Tax", description: "Field" },
  noTax: { id: "banking.reconcile.noTax", defaultMessage: "No tax", description: "Tax option" },
  defaultTax: {
    id: "banking.reconcile.defaultTax",
    defaultMessage: "{code} · {name} (included in the amount)",
    description: "Tax option: the account's default code, tax included in the bank amount",
  },
  otherAccount: {
    id: "banking.reconcile.otherAccount",
    defaultMessage: "{direction, select, out {To account} other {From account}}",
    description: "Field: the other bank account of a transfer",
  },
  chooseBank: {
    id: "banking.reconcile.chooseBank",
    defaultMessage: "Choose a bank account",
    description: "Empty option of the transfer account select",
  },
  rule: { id: "banking.reconcile.rule", defaultMessage: "Rule", description: "Field" },
  chooseRule: {
    id: "banking.reconcile.chooseRule",
    defaultMessage: "Choose a rule",
    description: "Empty option of the rule select",
  },
  createAndMatch: {
    id: "banking.reconcile.createAndMatch",
    defaultMessage: "Create and match",
    description: "Button of the Create tab",
  },
  created: {
    id: "banking.reconcile.created",
    defaultMessage: "Created and matched",
    description: "Snackbar after create from line",
  },
  findIntro: {
    id: "banking.reconcile.findIntro",
    defaultMessage:
      "Search open invoices, bills and existing transactions, and tick one or many to match the line.",
    description: "Text of the Find & match tab",
  },
  openFind: {
    id: "banking.reconcile.openFind",
    defaultMessage: "Open Find & match (F)",
    description: "Button opening the Find & match window",
  },
  splitIntro: {
    id: "banking.reconcile.splitIntro",
    defaultMessage:
      "Match part of the line to a document and create the rest on an account — a bank fee netted from a deposit, for example.",
    description: "Text of the Split tab",
  },
  openSplit: {
    id: "banking.reconcile.openSplit",
    defaultMessage: "Open Split (S)",
    description: "Button opening the Split window",
  },
});

/** Reconciliation settings on the account page (F-05-T03 / T12). */
export const rs = defineMessages({
  open: {
    id: "banking.reconcileSettings.open",
    defaultMessage: "Reconciliation settings",
    description: "Button on the account page opening the reconciliation settings",
  },
  title: {
    id: "banking.reconcileSettings.title",
    defaultMessage: "Reconciliation settings",
    description: "Dialog title",
  },
  intro: {
    id: "banking.reconcileSettings.intro",
    defaultMessage:
      "Reconciliation is optional. Turned off, the reconcile screens are hidden; posting, reports, payroll and payments work the same.",
    description: "Dialog description",
  },
  enabled: {
    id: "banking.reconcileSettings.enabled",
    defaultMessage: "Reconcile this account",
    description: "Switch turning reconciliation on or off for the account",
  },
  openingBalance: {
    id: "banking.reconcileSettings.openingBalance",
    defaultMessage: "Opening reconciled balance",
    description: "Field: the balance already reconciled when reconciliation starts mid-history",
  },
  openingDate: {
    id: "banking.reconcileSettings.openingDate",
    defaultMessage: "Reconciled up to",
    description: "Field: the date of the opening reconciled balance",
  },
  openingHelp: {
    id: "banking.reconcileSettings.openingHelp",
    defaultMessage:
      "Starting mid-history? Enter the balance your last reconciliation ended on and its date; lines on or before that date are covered by it.",
    description: "Help under the opening balance fields",
  },
  window: {
    id: "banking.reconcileSettings.window",
    defaultMessage: "Suggest matches up to (days apart)",
    description: "Field: the date window of the suggestions, 0 to 60 days",
  },
  save: { id: "banking.reconcileSettings.save", defaultMessage: "Save", description: "Button" },
  cancel: {
    id: "banking.reconcileSettings.cancel",
    defaultMessage: "Cancel",
    description: "Button",
  },
  reconcile: {
    id: "banking.reconcileSettings.reconcile",
    defaultMessage: "Reconcile",
    description: "Link from the account page to the reconcile screen",
  },
  close: {
    id: "banking.reconcileSettings.close",
    defaultMessage: "Close",
    description: "Close button",
  },
});

/** Find & match and Split windows (F-05-T13, wireframes 62 and 63). */
export const fd = defineMessages({
  title: {
    id: "banking.reconcileFind.title",
    defaultMessage: "Find & match — {description} · {amount}",
    description: "Title of the Find & match window: the statement line",
  },
  search: {
    id: "banking.reconcileFind.search",
    defaultMessage: "Search contact, number, reference or amount",
    description: "Search box of the Find & match window",
  },
  kinds: {
    id: "banking.reconcileFind.kinds",
    defaultMessage: "What to search",
    description: "Accessible name of the kind filters",
  },
  invoices: {
    id: "banking.reconcileFind.invoices",
    defaultMessage: "Invoices",
    description: "Filter",
  },
  bills: { id: "banking.reconcileFind.bills", defaultMessage: "Bills", description: "Filter" },
  transactions: {
    id: "banking.reconcileFind.transactions",
    defaultMessage: "Transactions",
    description: "Filter: existing unreconciled transactions on the account",
  },
  window: {
    id: "banking.reconcileFind.window",
    defaultMessage: "Date ±{days} days",
    description: "Filter: only candidates dated within N days of the statement line",
  },
  candidates: {
    id: "banking.reconcileFind.candidates",
    defaultMessage: "Candidates",
    description: "Accessible name of the table of candidates",
  },
  colDate: { id: "banking.reconcileFind.colDate", defaultMessage: "Date", description: "Column" },
  colDocument: {
    id: "banking.reconcileFind.colDocument",
    defaultMessage: "Document",
    description: "Column",
  },
  colContact: {
    id: "banking.reconcileFind.colContact",
    defaultMessage: "Contact",
    description: "Column",
  },
  colAmount: {
    id: "banking.reconcileFind.colAmount",
    defaultMessage: "Open amount",
    description: "Column: open balance of a document, amount of a transaction",
  },
  tick: {
    id: "banking.reconcileFind.tick",
    defaultMessage: "Select {document}",
    description: "Accessible name of a candidate's checkbox",
  },
  kindInvoice: {
    id: "banking.reconcileFind.kindInvoice",
    defaultMessage: "Invoice {number}",
    description: "A candidate: a customer invoice",
  },
  kindBill: {
    id: "banking.reconcileFind.kindBill",
    defaultMessage: "Bill {number}",
    description: "A candidate: a supplier bill",
  },
  kindLedger: {
    id: "banking.reconcileFind.kindLedger",
    defaultMessage: "{journal} · {description}",
    description: "A candidate: an existing transaction (journal number and description)",
  },
  billUnavailable: {
    id: "banking.reconcileFind.billUnavailable",
    defaultMessage: "Bill payments from reconciliation aren't available yet",
    description: "Note on a bill that can't be paid by matching yet",
  },
  loading: {
    id: "banking.reconcileFind.loading",
    defaultMessage: "Searching…",
    description: "While candidates load",
  },
  none: {
    id: "banking.reconcileFind.none",
    defaultMessage: "Nothing found. Widen the dates or change the search.",
    description: "No candidate found",
  },
  selected: {
    id: "banking.reconcileFind.selected",
    defaultMessage: "Selected",
    description: "Total of the ticked candidates",
  },
  line: {
    id: "banking.reconcileFind.line",
    defaultMessage: "Statement line",
    description: "The statement line's amount",
  },
  difference: {
    id: "banking.reconcileFind.difference",
    defaultMessage: "Difference",
    description: "Statement line minus the selection",
  },
  totals: {
    id: "banking.reconcileFind.totals",
    defaultMessage: "Totals",
    description: "Accessible name of the totals",
  },
  centRule: {
    id: "banking.reconcileFind.centRule",
    defaultMessage: "Amounts must be equal to the cent",
    description: "Rule under the totals",
  },
  cancel: { id: "banking.reconcileFind.cancel", defaultMessage: "Cancel", description: "Button" },
  match: { id: "banking.reconcileFind.match", defaultMessage: "Match", description: "Button" },
  close: { id: "banking.reconcileFind.close", defaultMessage: "Close", description: "Button" },
  matchedMany: {
    id: "banking.reconcileFind.matchedMany",
    defaultMessage: "Matched to {count, plural, one {# item} other {# items}}",
    description: "Snackbar after Find & match",
  },
});

export const sp = defineMessages({
  title: {
    id: "banking.reconcileSplit.title",
    defaultMessage: "Split — {description} · {amount}",
    description: "Title of the Split window: the statement line",
  },
  intro: {
    id: "banking.reconcileSplit.intro",
    defaultMessage: "Each part is matched or created on its own; the parts add up to the line.",
    description: "Text of the Split window",
  },
  matchedParts: {
    id: "banking.reconcileSplit.matchedParts",
    defaultMessage: "Part matched to a document or transaction",
    description: "Heading: the parts matched to existing documents",
  },
  createdPart: {
    id: "banking.reconcileSplit.createdPart",
    defaultMessage: "Part created on an account",
    description: "Heading: the remainder, created as a spend or receive line (e.g. a bank fee)",
  },
  amount: {
    id: "banking.reconcileSplit.amount",
    defaultMessage: "Amount",
    description: "Field: the signed amount of the created part (negative = money out)",
  },
  amountHelp: {
    id: "banking.reconcileSplit.amountHelp",
    defaultMessage:
      "Negative for money out (a bank fee kept from a deposit), positive for money in.",
    description: "Help under the created part's amount",
  },
  parts: { id: "banking.reconcileSplit.parts", defaultMessage: "Parts", description: "Total" },
  left: {
    id: "banking.reconcileSplit.left",
    defaultMessage: "Left to split",
    description: "Statement line minus the parts",
  },
  leftRule: {
    id: "banking.reconcileSplit.leftRule",
    defaultMessage: "Split is saved only when nothing is left to split",
    description: "Rule under the totals",
  },
  submit: {
    id: "banking.reconcileSplit.submit",
    defaultMessage: "Split and match",
    description: "Button",
  },
  done: {
    id: "banking.reconcileSplit.done",
    defaultMessage: "Split and matched",
    description: "Snackbar after a split",
  },
});

/** Reconciliation report screen (F-05-T14, wireframe 64). Labels match the export's rows. */
export const rp = defineMessages({
  title: {
    id: "banking.reconcileReport.title",
    defaultMessage: "Bank reconciliation — {name}",
    description: "Page heading of the reconciliation report",
  },
  back: {
    id: "banking.reconcileReport.back",
    defaultMessage: "Back to reconciling",
    description: "Link from the report to the reconcile screen",
  },
  backToAccount: {
    id: "banking.reconcileReport.backToAccount",
    defaultMessage: "Back to the account",
    description: "Link from the report to the account page (reconciliation off)",
  },
  asAt: {
    id: "banking.reconcileReport.asAt",
    defaultMessage: "As at {date}",
    description: "The report's date",
  },
  asOf: {
    id: "banking.reconcileReport.asOf",
    defaultMessage: "As at",
    description: "Field: the report's date",
  },
  run: { id: "banking.reconcileReport.run", defaultMessage: "Update", description: "Button" },
  sourceStatement: {
    id: "banking.reconcileReport.sourceStatement",
    defaultMessage: "Statement balance entered for {date}",
    description: "Where the statement balance comes from: the bank's statement",
  },
  sourceLines: {
    id: "banking.reconcileReport.sourceLines",
    defaultMessage: "Statement balance from the opening balance and the imported lines",
    description: "Where the statement balance comes from: computed from the statement lines",
  },
  summary: {
    id: "banking.reconcileReport.summary",
    defaultMessage: "Summary",
    description: "Section",
  },
  statementBalance: {
    id: "banking.reconcileReport.statementBalance",
    defaultMessage: "Statement balance",
    description: "Row",
  },
  reconciledBalance: {
    id: "banking.reconcileReport.reconciledBalance",
    defaultMessage: "Reconciled ledger balance",
    description: "Row: opening reconciled balance + matched ledger lines",
  },
  difference: {
    id: "banking.reconcileReport.difference",
    defaultMessage: "Difference",
    description: "Row: statement balance − reconciled ledger balance",
  },
  differenceChip: {
    id: "banking.reconcileReport.differenceChip",
    defaultMessage: "Difference {amount}",
    description: "Chip, green at $0.00",
  },
  explained: {
    id: "banking.reconcileReport.explained",
    defaultMessage: "Explained by",
    description: "Section",
  },
  unreconciledCount: {
    id: "banking.reconcileReport.unreconciledCount",
    defaultMessage: "Unreconciled statement lines ({count})",
    description: "Row: count and total of the statement lines not matched",
  },
  unpresentedCount: {
    id: "banking.reconcileReport.unpresentedCount",
    defaultMessage: "Unpresented ledger items ({count})",
    description: "Row: count and total of the ledger lines not on a statement",
  },
  ledgerBalance: {
    id: "banking.reconcileReport.ledgerBalance",
    defaultMessage: "Ledger balance",
    description: "Row: the account's general-ledger balance on the date",
  },
  unreconciled: {
    id: "banking.reconcileReport.unreconciled",
    defaultMessage: "Unreconciled statement lines",
    description: "Section: statement lines not matched",
  },
  unreconciledTotal: {
    id: "banking.reconcileReport.unreconciledTotal",
    defaultMessage: "Total unreconciled statement lines",
    description: "Total row",
  },
  unpresented: {
    id: "banking.reconcileReport.unpresented",
    defaultMessage: "Unpresented ledger items",
    description:
      "Section: ledger lines not on a statement (cheques not cashed, deposits in transit)",
  },
  unpresentedTotal: {
    id: "banking.reconcileReport.unpresentedTotal",
    defaultMessage: "Total unpresented ledger items",
    description: "Total row",
  },
  colDate: { id: "banking.reconcileReport.colDate", defaultMessage: "Date", description: "Column" },
  colDescription: {
    id: "banking.reconcileReport.colDescription",
    defaultMessage: "Description",
    description: "Column",
  },
  colJournal: {
    id: "banking.reconcileReport.colJournal",
    defaultMessage: "Journal",
    description: "Column",
  },
  colAmount: {
    id: "banking.reconcileReport.colAmount",
    defaultMessage: "Amount",
    description: "Column",
  },
  none: {
    id: "banking.reconcileReport.none",
    defaultMessage: "None",
    description: "An empty list of items",
  },
  progress: {
    id: "banking.reconcileReport.progress",
    defaultMessage: "{done} of {total} lines reconciled.",
    description: "Footnote",
  },
  opening: {
    id: "banking.reconcileReport.opening",
    defaultMessage: "Reconciled since the opening reconciled balance ({amount} on {date}).",
    description: "Footnote when reconciliation started mid-history",
  },
  footnote: {
    id: "banking.reconcileReport.footnote",
    defaultMessage:
      "Reconciliation is optional. Unreconciling asks for a reason and is audited; reconciled lines in a locked bank period need the unlock permission.",
    description: "Footnote",
  },
  export: { id: "banking.reconcileReport.export", defaultMessage: "Export", description: "Group" },
  exportPdf: {
    id: "banking.reconcileReport.exportPdf",
    defaultMessage: "PDF",
    description: "Export link",
  },
  exportXlsx: {
    id: "banking.reconcileReport.exportXlsx",
    defaultMessage: "Excel (.xlsx)",
    description: "Export link",
  },
  print: { id: "banking.reconcileReport.print", defaultMessage: "Print", description: "Button" },
  loading: {
    id: "banking.reconcileReport.loading",
    defaultMessage: "Loading the report…",
    description: "Loading state",
  },
  loadFailed: {
    id: "banking.reconcileReport.loadFailed",
    defaultMessage: "The reconciliation report couldn't be loaded.",
    description: "Error state",
  },
});
