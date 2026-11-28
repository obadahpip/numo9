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
    defaultMessage: "Check your connection and try again.",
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
