import { defineMessages } from "@/i18n";

/** Adjusted trial balance screen (K-10-T07). */
export const adj = defineMessages({
  title: {
    id: "reports.adjusted.title",
    defaultMessage: "Adjusted trial balance",
    description: "Title of the adjusted trial balance screen",
  },
  intro: {
    id: "reports.adjusted.intro",
    defaultMessage:
      "The trial balance sorted by account code, the proposed adjustments you draft beside it, and the adjusted balance. Drafts never touch the ledger until they are posted.",
    description: "Sentence under the adjusted trial balance title",
  },
  book: {
    id: "reports.adjusted.book",
    defaultMessage: "Book",
    description: "Label of the accounting / tax book switch",
  },
  bookAccounting: {
    id: "reports.adjusted.bookAccounting",
    defaultMessage: "Accounting",
    description: "Book switch option: the accounting book",
  },
  bookTax: {
    id: "reports.adjusted.bookTax",
    defaultMessage: "Tax",
    description: "Book switch option: the tax book",
  },
  from: {
    id: "reports.adjusted.from",
    defaultMessage: "From",
    description: "Start date of the period",
  },
  to: {
    id: "reports.adjusted.to",
    defaultMessage: "To",
    description: "End date of the period",
  },
  update: {
    id: "reports.adjusted.update",
    defaultMessage: "Update",
    description: "Run the adjusted trial balance again with the chosen dates and book",
  },
  newAdjustment: {
    id: "reports.adjusted.newAdjustment",
    defaultMessage: "New adjustment",
    description: "Button opening an empty adjustment drawer",
  },
  failed: {
    id: "reports.adjusted.failed",
    defaultMessage: "The adjusted trial balance couldn't be loaded.",
    description: "Error when the adjusted trial balance request fails",
  },
  retry: {
    id: "reports.adjusted.retry",
    defaultMessage: "Try again",
    description: "Retry loading the adjusted trial balance",
  },
  caption: {
    id: "reports.adjusted.caption",
    defaultMessage: "Adjusted trial balance, {from} to {to}",
    description: "Table caption with the period",
  },
  account: {
    id: "reports.adjusted.account",
    defaultMessage: "Account",
    description: "Column: account",
  },
  opening: {
    id: "reports.adjusted.opening",
    defaultMessage: "Opening",
    description: "Column: opening balance (signed; credit in brackets)",
  },
  debits: {
    id: "reports.adjusted.debits",
    defaultMessage: "Debits",
    description: "Column: debits of the period",
  },
  credits: {
    id: "reports.adjusted.credits",
    defaultMessage: "Credits",
    description: "Column: credits of the period",
  },
  closing: {
    id: "reports.adjusted.closing",
    defaultMessage: "Closing",
    description: "Column: closing balance (signed; credit in brackets)",
  },
  adjustments: {
    id: "reports.adjusted.adjustments",
    defaultMessage: "Adjustments",
    description: "Column: the AJE chips of the row",
  },
  adjDebit: {
    id: "reports.adjusted.adjDebit",
    defaultMessage: "Adj. Dr",
    description: "Column: debit of the proposed adjustments (abbreviated)",
  },
  adjCredit: {
    id: "reports.adjusted.adjCredit",
    defaultMessage: "Adj. Cr",
    description: "Column: credit of the proposed adjustments (abbreviated)",
  },
  adjustedDebit: {
    id: "reports.adjusted.adjustedDebit",
    defaultMessage: "Adjusted Dr",
    description: "Column: adjusted debit balance",
  },
  adjustedCredit: {
    id: "reports.adjusted.adjustedCredit",
    defaultMessage: "Adjusted Cr",
    description: "Column: adjusted credit balance",
  },
  total: {
    id: "reports.adjusted.total",
    defaultMessage: "Total",
    description: "Totals row",
  },
  accountLabel: {
    id: "reports.adjusted.accountLabel",
    defaultMessage: "{code} · {name}",
    description: "An account: its code and name",
  },
  confirmItem: {
    id: "reports.adjusted.confirmItem",
    defaultMessage: "{label} · {amount} · {description}",
    description: "One adjustment in the post confirmation: number, amount, description",
  },
  addToRow: {
    id: "reports.adjusted.addToRow",
    defaultMessage: "Add an adjustment to {account}",
    description: "Row button opening the drawer with the row's account",
  },
  openChip: {
    id: "reports.adjusted.openChip",
    defaultMessage: "Open {label}",
    description: "An AJE chip on a row: opens that adjustment",
  },
  empty: {
    id: "reports.adjusted.empty",
    defaultMessage: "Nothing posted and no adjustment proposed in this period.",
    description: "Empty adjusted trial balance",
  },
  balanced: {
    id: "reports.adjusted.balanced",
    defaultMessage:
      "✓ Adjusted = trial balance + proposed adjustments on every line. Debits {debit} = credits {credit}.",
    description: "Check strip when the adjusted columns balance",
  },
  unbalanced: {
    id: "reports.adjusted.unbalanced",
    defaultMessage:
      "The adjusted columns are out by {difference}: an adjustment isn't balanced yet. It can't be posted until it is.",
    description: "Check strip when a draft adjustment is unbalanced",
  },
  listTitle: {
    id: "reports.adjusted.listTitle",
    defaultMessage: "Proposed adjustments",
    description: "Heading of the adjustments list",
  },
  listEmpty: {
    id: "reports.adjusted.listEmpty",
    defaultMessage: "No adjustments yet. Use + on a row or New adjustment to draft one.",
    description: "Empty adjustments list",
  },
  select: {
    id: "reports.adjusted.select",
    defaultMessage: "Select {label}",
    description: "Checkbox selecting an adjustment for posting",
  },
  colNumber: {
    id: "reports.adjusted.colNumber",
    defaultMessage: "No.",
    description: "Adjustments list column: AJE number",
  },
  colDate: {
    id: "reports.adjusted.colDate",
    defaultMessage: "Date",
    description: "Adjustments list column: date",
  },
  colDescription: {
    id: "reports.adjusted.colDescription",
    defaultMessage: "Description",
    description: "Adjustments list column: description",
  },
  colType: {
    id: "reports.adjusted.colType",
    defaultMessage: "Type",
    description: "Adjustments list column: journal type",
  },
  colBook: {
    id: "reports.adjusted.colBook",
    defaultMessage: "Book",
    description: "Adjustments list column: book",
  },
  colAmount: {
    id: "reports.adjusted.colAmount",
    defaultMessage: "Amount",
    description: "Adjustments list column: total debits",
  },
  colState: {
    id: "reports.adjusted.colState",
    defaultMessage: "Status",
    description: "Adjustments list column: status (Draft, Posted, Discarded)",
  },
  postSelected: {
    id: "reports.adjusted.postSelected",
    defaultMessage: "{count, plural, one {Post selected (#)} other {Post selected (#)}}",
    description: "Posts the selected adjustments",
  },
  discardSelected: {
    id: "reports.adjusted.discardSelected",
    defaultMessage: "Discard selected",
    description: "Discards the selected adjustments",
  },
  postHint: {
    id: "reports.adjusted.postHint",
    defaultMessage:
      "Only balanced drafts can be posted. Each becomes a manual journal of its type and book; journals at or above the approval threshold are sent for approval.",
    description: "Hint next to Post selected",
  },
  confirmTitle: {
    id: "reports.adjusted.confirmTitle",
    defaultMessage: "{count, plural, one {Post # adjustment?} other {Post # adjustments?}}",
    description: "Title of the post confirmation dialog",
  },
  confirmBody: {
    id: "reports.adjusted.confirmBody",
    defaultMessage:
      "Lock dates and closed periods are checked. An adjustment that needs approval is sent to an approver and posts when approved; it stays in the Adjustments columns until then.",
    description: "Body of the post confirmation dialog",
  },
  confirm: {
    id: "reports.adjusted.confirm",
    defaultMessage: "Post",
    description: "Confirm posting",
  },
  cancel: {
    id: "reports.adjusted.cancel",
    defaultMessage: "Cancel",
    description: "Cancel",
  },
  close: {
    id: "reports.adjusted.close",
    defaultMessage: "Close",
    description: "Close a dialog or drawer",
  },
  outcomePosted: {
    id: "reports.adjusted.outcomePosted",
    defaultMessage: "{label} posted as {journal}.",
    description: "Post outcome: posted with its journal number",
  },
  outcomeSubmitted: {
    id: "reports.adjusted.outcomeSubmitted",
    defaultMessage: "{label} sent for approval.",
    description: "Post outcome: sent for approval",
  },
  outcomeRefused: {
    id: "reports.adjusted.outcomeRefused",
    defaultMessage: "{label} not posted: {reason}",
    description: "Post outcome: refused with the reason",
  },
  actionFailed: {
    id: "reports.adjusted.actionFailed",
    defaultMessage: "That didn't work: {reason}",
    description: "A request failed with the server's reason",
  },
  unknownError: {
    id: "reports.adjusted.unknownError",
    defaultMessage: "Please try again.",
    description: "Fallback reason when the server gives none",
  },
  stateDraft: {
    id: "reports.adjusted.stateDraft",
    defaultMessage: "Draft",
    description: "Adjustment state: draft",
  },
  stateAwaiting: {
    id: "reports.adjusted.stateAwaiting",
    defaultMessage: "Awaiting approval",
    description: "Adjustment state: its journal is waiting for an approver",
  },
  statePosted: {
    id: "reports.adjusted.statePosted",
    defaultMessage: "Posted",
    description: "Adjustment state: posted",
  },
  stateDiscarded: {
    id: "reports.adjusted.stateDiscarded",
    defaultMessage: "Discarded",
    description: "Adjustment state: discarded",
  },
  problemCount: {
    id: "reports.adjusted.problemCount",
    defaultMessage: "{count, plural, one {# problem} other {# problems}}",
    description: "A draft that can't be posted yet: number of problems",
  },
  typeAdjusting: {
    id: "reports.adjusted.typeAdjusting",
    defaultMessage: "Adjusting",
    description: "Journal type: adjusting",
  },
  typeReclass: {
    id: "reports.adjusted.typeReclass",
    defaultMessage: "Reclass",
    description: "Journal type: reclassification",
  },
  typeTaxAdjustment: {
    id: "reports.adjusted.typeTaxAdjustment",
    defaultMessage: "Tax adjustment",
    description: "Journal type: tax adjustment (tax book only)",
  },
  bookBoth: {
    id: "reports.adjusted.bookBoth",
    defaultMessage: "Both books",
    description: "Adjustment book: both books",
  },
  bookAccountingOnly: {
    id: "reports.adjusted.bookAccountingOnly",
    defaultMessage: "Accounting only",
    description: "Adjustment book: the accounting book only",
  },
  bookTaxOnly: {
    id: "reports.adjusted.bookTaxOnly",
    defaultMessage: "Tax only",
    description: "Adjustment book: the tax book only",
  },
});

/** The adjustment drawer (K-10-T07, wireframe K-10.2). */
export const drawer = defineMessages({
  newTitle: {
    id: "reports.adjusted.drawer.newTitle",
    defaultMessage: "New adjustment",
    description: "Drawer title for a new adjustment",
  },
  editTitle: {
    id: "reports.adjusted.drawer.editTitle",
    defaultMessage: "{label} · {state}",
    description: "Drawer title for an existing adjustment: number and state",
  },
  date: {
    id: "reports.adjusted.drawer.date",
    defaultMessage: "Date",
    description: "Adjustment date",
  },
  journalType: {
    id: "reports.adjusted.drawer.journalType",
    defaultMessage: "Journal type",
    description: "Adjustment journal type",
  },
  book: {
    id: "reports.adjusted.drawer.book",
    defaultMessage: "Book",
    description: "Adjustment book (both, accounting only, tax only)",
  },
  description: {
    id: "reports.adjusted.drawer.description",
    defaultMessage: "Description",
    description: "What the adjustment is for",
  },
  accountOfLine: {
    id: "reports.adjusted.drawer.accountOfLine",
    defaultMessage: "Account, line {line}",
    description: "Accessible name of a line's account picker",
  },
  debitOfLine: {
    id: "reports.adjusted.drawer.debitOfLine",
    defaultMessage: "Debit, line {line}",
    description: "Accessible name of a line's debit",
  },
  creditOfLine: {
    id: "reports.adjusted.drawer.creditOfLine",
    defaultMessage: "Credit, line {line}",
    description: "Accessible name of a line's credit",
  },
  noteOfLine: {
    id: "reports.adjusted.drawer.noteOfLine",
    defaultMessage: "Line note, line {line}",
    description: "Accessible name of a line's note",
  },
  categoryOfLine: {
    id: "reports.adjusted.drawer.categoryOfLine",
    defaultMessage: "Schedule 1 category, line {line}",
    description: "Accessible name of a tax adjustment line's category",
  },
  removeLine: {
    id: "reports.adjusted.drawer.removeLine",
    defaultMessage: "Remove line {line}",
    description: "Removes a line",
  },
  chooseAccount: {
    id: "reports.adjusted.drawer.chooseAccount",
    defaultMessage: "Choose an account",
    description: "Placeholder of the account picker",
  },
  noCategory: {
    id: "reports.adjusted.drawer.noCategory",
    defaultMessage: "No category",
    description: "Option: no Schedule 1 category",
  },
  addLine: {
    id: "reports.adjusted.drawer.addLine",
    defaultMessage: "Add line",
    description: "Adds a line",
  },
  balanced: {
    id: "reports.adjusted.drawer.balanced",
    defaultMessage: "Debits {debit} = credits {credit}",
    description: "Balance meter when balanced",
  },
  outOfBalance: {
    id: "reports.adjusted.drawer.outOfBalance",
    defaultMessage: "Out of balance by {difference} (debits {debit}, credits {credit})",
    description: "Balance meter when not balanced",
  },
  problemsTitle: {
    id: "reports.adjusted.drawer.problemsTitle",
    defaultMessage: "Can't be posted yet",
    description: "Heading of the server's problems for a draft",
  },
  readOnly: {
    id: "reports.adjusted.drawer.readOnly",
    defaultMessage: "This adjustment is {state}: it can't be changed.",
    description: "Drawer note for a posted, discarded or awaiting adjustment",
  },
  journal: {
    id: "reports.adjusted.drawer.journal",
    defaultMessage: "Journal {number}",
    description: "Link to the journal the adjustment became",
  },
  discard: {
    id: "reports.adjusted.drawer.discard",
    defaultMessage: "Discard",
    description: "Discards the adjustment (its number stays taken)",
  },
  save: {
    id: "reports.adjusted.drawer.save",
    defaultMessage: "Save draft",
    description: "Saves the adjustment as a draft",
  },
  saveNext: {
    id: "reports.adjusted.drawer.saveNext",
    defaultMessage: "Save & next",
    description: "Saves and opens a blank adjustment",
  },
});

/** Send to working paper (K-10-T08). */
export const wp = defineMessages({
  send: {
    id: "reports.adjusted.workingPaper.send",
    defaultMessage: "Send to working paper",
    description: "Button sending the adjusted trial balance to a working paper template (L-03)",
  },
  soon: {
    id: "reports.adjusted.workingPaper.soon",
    defaultMessage: "Working paper templates are coming soon.",
    description: "Note under the disabled Send to working paper button",
  },
  title: {
    id: "reports.adjusted.workingPaper.title",
    defaultMessage: "Send to working paper",
    description: "Title of the Send to working paper dialog",
  },
  body: {
    id: "reports.adjusted.workingPaper.body",
    defaultMessage:
      "Creates a working paper from this run: the book, the period, every row and the totals, exactly as on the screen.",
    description: "Body of the Send to working paper dialog",
  },
  template: {
    id: "reports.adjusted.workingPaper.template",
    defaultMessage: "Template",
    description: "Working paper template picker",
  },
  create: {
    id: "reports.adjusted.workingPaper.create",
    defaultMessage: "Create working paper",
    description: "Creates the working paper",
  },
  made: {
    id: "reports.adjusted.workingPaper.made",
    defaultMessage: "Open {name}",
    description: "Link to the working paper just created",
  },
});
