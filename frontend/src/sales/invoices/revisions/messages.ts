import { defineMessages } from "@/i18n";

/** Invoice revisions (D-03b-T18…T23): revision mode, confirmation, history, diff, conflict. */
export const rm = defineMessages({
  edit: {
    id: "sales.revision.edit",
    defaultMessage: "Revise",
    description: "Action bar button on a posted invoice: starts a revision",
  },
  modeTitle: {
    id: "sales.revision.modeTitle",
    defaultMessage: "Revising invoice {number}",
    description: "Heading of the revision-mode notice",
  },
  notice: {
    id: "sales.revision.notice",
    defaultMessage:
      "Editing a posted invoice creates revision {next}. The original stays in history.",
    description: "Revision-mode notice (§3.4 flow 2)",
  },
  kinds: {
    id: "sales.revision.kinds",
    defaultMessage: "What changed",
    description: "Group label of the reason chips",
  },
  kindPrice: {
    id: "sales.revision.kindPrice",
    defaultMessage: "Price correction",
    description: "Reason chip",
  },
  kindQuantity: {
    id: "sales.revision.kindQuantity",
    defaultMessage: "Quantity",
    description: "Reason chip",
  },
  kindTax: { id: "sales.revision.kindTax", defaultMessage: "Tax", description: "Reason chip" },
  kindOther: {
    id: "sales.revision.kindOther",
    defaultMessage: "Other",
    description: "Reason chip",
  },
  reason: {
    id: "sales.revision.reason",
    defaultMessage: "Reason for the revision",
    description: "Field label",
  },
  reasonHint: {
    id: "sales.revision.reasonHint",
    defaultMessage: "Required. It is kept in the invoice history and the audit log.",
    description: "Reason field hint",
  },
  reasonRequired: {
    id: "sales.revision.reasonRequired",
    defaultMessage: "Say why the invoice is revised.",
    description: "Reason field error",
  },
  lateAdjustment: {
    id: "sales.revision.lateAdjustment",
    defaultMessage:
      "Report the tax difference on the next open GST/HST return (late adjustment). The filed return stays as filed.",
    description: "Checkbox shown when the revision is dated in a filed tax period",
  },
  save: {
    id: "sales.revision.save",
    defaultMessage: "Save revision",
    description: "Button",
  },
  saving: { id: "sales.revision.saving", defaultMessage: "Saving…", description: "Busy button" },
  cancel: {
    id: "sales.revision.cancel",
    defaultMessage: "Cancel revision",
    description: "Button: leave revision mode, discarding the changes",
  },
  saved: {
    id: "sales.revision.saved",
    defaultMessage: "Revision {number} saved. The previous version stays in history.",
    description: "Notice after saving",
  },
  failed: {
    id: "sales.revision.failed",
    defaultMessage: "The revision can't be saved: correct the fields shown.",
    description: "Fallback refusal",
  },
  actions: {
    id: "sales.revision.actions",
    defaultMessage: "Revision actions",
    description: "Toolbar name in revision mode",
  },
  confirmTitle: {
    id: "sales.revision.confirmTitle",
    defaultMessage: "Save revision {number}?",
    description: "Confirmation dialog title",
  },
  confirmIntro: {
    id: "sales.revision.confirmIntro",
    defaultMessage: "This is what saving posts to the ledger.",
    description: "Confirmation dialog description",
  },
  consequences: {
    id: "sales.revision.consequences",
    defaultMessage: "Ledger changes",
    description: "Name of the list of deltas",
  },
  deltaAr: {
    id: "sales.revision.deltaAr",
    defaultMessage: "AR for {customer} {amount}",
    description: "Accounts receivable change for the customer, e.g. AR for Acme −113.00",
  },
  deltaTax: {
    id: "sales.revision.deltaTax",
    defaultMessage:
      "{role, select, gst_hst_payable {GST/HST} pst_payable {PST} qst_payable {QST} other {{name}}} {amount}",
    description: "Tax control account change, e.g. GST/HST −13.00",
  },
  deltaReverses: {
    id: "sales.revision.deltaReverses",
    defaultMessage: "Reverses JE {number}",
    description: "The journal entry reversed",
  },
  deltaPosts: {
    id: "sales.revision.deltaPosts",
    defaultMessage: "Posts JE {number}",
    description: "The journal entry posted",
  },
  confirmTotal: {
    id: "sales.revision.confirmTotal",
    defaultMessage: "Invoice total {before} → {after} ({delta}).",
    description: "Total before and after",
  },
  creditReleased: {
    id: "sales.revision.creditReleased",
    defaultMessage:
      "{amount} already paid is more than the new total: it will be held as customer credit for {customer}.",
    description: "Excess payment moved to customer credit",
  },
  confirmLate: {
    id: "sales.revision.confirmLate",
    defaultMessage: "The tax difference is reported on the next open GST/HST return.",
    description: "Late adjustment consequence",
  },
  backToEditing: {
    id: "sales.revision.backToEditing",
    defaultMessage: "Back to editing",
    description: "Safe button of the confirmation dialog",
  },
  confirmSave: {
    id: "sales.revision.confirmSave",
    defaultMessage: "Save revision {number}",
    description: "Confirm button",
  },
  checking: {
    id: "sales.revision.checking",
    defaultMessage: "Checking…",
    description: "Busy button while the server previews the revision",
  },
  close: { id: "sales.revision.close", defaultMessage: "Close", description: "Dialog close" },
  revised: {
    id: "sales.revision.revised",
    defaultMessage: "Revised",
    description: "Badge of an invoice with a revision (101-1…)",
  },
  revisedTitle: {
    id: "sales.revision.revisedTitle",
    defaultMessage: "Revised: this is revision {revision} of the invoice",
    description: "Tooltip of the Revised badge",
  },
  selector: {
    id: "sales.revision.selector",
    defaultMessage: "Revisions",
    description: "Name of the revision selector (101 · 101-1 · 101-2)",
  },
  selectorHint: {
    id: "sales.revision.selectorHint",
    defaultMessage: "Use the left and right arrow keys to switch revisions.",
    description: "Keyboard hint of the selector",
  },
  currentMark: {
    id: "sales.revision.currentMark",
    defaultMessage: "{number} (current)",
    description: "Accessible name of the current revision in the selector",
  },
  history: {
    id: "sales.revision.history",
    defaultMessage: "History",
    description: "Heading of the revision timeline",
  },
  historyIssued: {
    id: "sales.revision.historyIssued",
    defaultMessage: "{number} issued {date}",
    description: "Timeline: the first version",
  },
  historyRevised: {
    id: "sales.revision.historyRevised",
    defaultMessage: "{number} revised {date}",
    description: "Timeline: a revision",
  },
  historyBy: {
    id: "sales.revision.historyBy",
    defaultMessage: "by {name}",
    description: "Timeline: who saved it",
  },
  historyTotal: {
    id: "sales.revision.historyTotal",
    defaultMessage: "Total {total} · tax {tax}",
    description: "Timeline: the revision's figures",
  },
  historyJournals: {
    id: "sales.revision.historyJournals",
    defaultMessage:
      "{reverses, select, none {Posted JE {posts}} other {Reversal JE {reverses} · posted JE {posts}}}",
    description: "Timeline: the journals of the revision",
  },
  statusCurrent: {
    id: "sales.revision.statusCurrent",
    defaultMessage: "Current",
    description: "Timeline badge",
  },
  statusSuperseded: {
    id: "sales.revision.statusSuperseded",
    defaultMessage: "Superseded",
    description: "Timeline badge",
  },
  pdf: {
    id: "sales.revision.pdf",
    defaultMessage: "PDF of {number}",
    description: "Link to the PDF of one revision",
  },
  viewingTitle: {
    id: "sales.revision.viewingTitle",
    defaultMessage: "Invoice {number}",
    description: "Heading when viewing a superseded revision",
  },
  viewingNotice: {
    id: "sales.revision.viewingNotice",
    defaultMessage:
      "You're viewing {number} as issued on {issued}. It was superseded on {date} by {current}; the ledger and reports use {current}.",
    description: "Notice when viewing a superseded revision",
  },
  viewCurrent: {
    id: "sales.revision.viewCurrent",
    defaultMessage: "Open the current version ({number})",
    description: "Button back to the editor",
  },
  loadFailed: {
    id: "sales.revision.loadFailed",
    defaultMessage: "The revisions couldn't be loaded.",
    description: "Error",
  },
  retry: { id: "sales.revision.retry", defaultMessage: "Retry", description: "Button" },
  diffTitle: {
    id: "sales.revision.diffTitle",
    defaultMessage: "What changed from {before} to {after}",
    description: "Heading of the diff view",
  },
  diffCompare: {
    id: "sales.revision.diffCompare",
    defaultMessage: "Compare {before} with {after}",
    description: "Button opening the diff of a revision against the previous one",
  },
  diffSummary: {
    id: "sales.revision.diffSummary",
    defaultMessage: "Total {total} · tax {tax}",
    description: "Diff totals line (deltas)",
  },
  diffNone: {
    id: "sales.revision.diffNone",
    defaultMessage: "Nothing printed on the invoice changed (the journals were still reposted).",
    description: "Diff with no changes",
  },
  diffLines: {
    id: "sales.revision.diffLines",
    defaultMessage: "Lines",
    description: "Caption of the lines table",
  },
  diffLine: { id: "sales.revision.diffLine", defaultMessage: "Line", description: "Column" },
  diffChange: { id: "sales.revision.diffChange", defaultMessage: "Change", description: "Column" },
  diffDescription: {
    id: "sales.revision.diffDescription",
    defaultMessage: "Description",
    description: "Column",
  },
  diffQuantity: {
    id: "sales.revision.diffQuantity",
    defaultMessage: "Quantity",
    description: "Column",
  },
  diffUnit: { id: "sales.revision.diffUnit", defaultMessage: "Unit price", description: "Column" },
  diffTaxCode: { id: "sales.revision.diffTaxCode", defaultMessage: "Tax", description: "Column" },
  diffAmount: { id: "sales.revision.diffAmount", defaultMessage: "Amount", description: "Column" },
  diffDelta: {
    id: "sales.revision.diffDelta",
    defaultMessage: "Difference",
    description: "Column",
  },
  changeKind: {
    id: "sales.revision.changeKind",
    defaultMessage: "{change, select, added {Added} removed {Removed} other {Changed}}",
    description: "Kind of line change",
  },
  diffBefore: {
    id: "sales.revision.diffBefore",
    defaultMessage: "was {value}",
    description: "Screen-reader prefix of an old value",
  },
  diffAfter: {
    id: "sales.revision.diffAfter",
    defaultMessage: "now {value}",
    description: "Screen-reader prefix of a new value",
  },
  diffDetails: {
    id: "sales.revision.diffDetails",
    defaultMessage: "Invoice details",
    description: "Caption of the header changes table",
  },
  diffTaxes: {
    id: "sales.revision.diffTaxes",
    defaultMessage: "Tax per component",
    description: "Caption of the tax changes table",
  },
  diffField: { id: "sales.revision.diffField", defaultMessage: "Field", description: "Column" },
  diffWas: { id: "sales.revision.diffWas", defaultMessage: "Before", description: "Column" },
  diffNow: { id: "sales.revision.diffNow", defaultMessage: "After", description: "Column" },
  field: {
    id: "sales.revision.field",
    defaultMessage:
      "{field, select, issue_date {Invoice date} due_date {Due date} terms {Terms} reference {Reference} notes {Notes} currency {Currency} tax_included {Amounts include tax} subtotal {Subtotal} discount_total {Discount} total {Total} customer {Customer} other {{field}}}",
    description: "Name of a changed invoice field",
  },
  empty: { id: "sales.revision.empty", defaultMessage: "(empty)", description: "No value" },
  diffFailed: {
    id: "sales.revision.diffFailed",
    defaultMessage: "The changes couldn't be loaded.",
    description: "Error",
  },
  conflictTitle: {
    id: "sales.revision.conflictTitle",
    defaultMessage: "Someone else saved this invoice",
    description: "Conflict dialog title (409)",
  },
  conflictBody: {
    id: "sales.revision.conflictBody",
    defaultMessage: "{name} saved revision {number} {when} — reload to continue.",
    description: "Conflict dialog: who saved what, when",
  },
  conflictUnknown: {
    id: "sales.revision.conflictUnknown",
    defaultMessage: "Someone else saved this invoice since you opened it — reload to continue.",
    description: "Conflict dialog when the newest revision can't be read",
  },
  someone: {
    id: "sales.revision.someone",
    defaultMessage: "Someone",
    description: "Unnamed person",
  },
  conflictWhen: {
    id: "sales.revision.conflictWhen",
    defaultMessage: "{minutes, plural, =0 {just now} one {# minute ago} other {# minutes ago}}",
    description: "How long ago the other revision was saved",
  },
  conflictKeep: {
    id: "sales.revision.conflictKeep",
    defaultMessage:
      "Your changes aren't saved yet and aren't lost: copy them before you reload, then apply them to the new version.",
    description: "Conflict dialog: own input",
  },
  yourChanges: {
    id: "sales.revision.yourChanges",
    defaultMessage: "Your changes (not saved)",
    description: "Label of the read-only text of own input",
  },
  copy: {
    id: "sales.revision.copy",
    defaultMessage: "Copy my changes",
    description: "Button: own input to the clipboard",
  },
  copied: {
    id: "sales.revision.copied",
    defaultMessage: "Your changes are on the clipboard.",
    description: "Copy done",
  },
  copyFailed: {
    id: "sales.revision.copyFailed",
    defaultMessage: "The clipboard isn't available: select the text above and copy it.",
    description: "Copy failed",
  },
  viewTheirs: {
    id: "sales.revision.viewTheirs",
    defaultMessage: "View their changes",
    description: "Button: the diff of the other person's revision",
  },
  hideTheirs: {
    id: "sales.revision.hideTheirs",
    defaultMessage: "Hide their changes",
    description: "Button",
  },
  reload: {
    id: "sales.revision.reload",
    defaultMessage: "Reload",
    description: "Button: load the invoice as saved now",
  },
  reloaded: {
    id: "sales.revision.reloaded",
    defaultMessage:
      "Reloaded {number}. You're still revising it: apply your changes again and save.",
    description: "Notice after reload",
  },
  textTitle: {
    id: "sales.revision.textTitle",
    defaultMessage: "My revision of invoice {number} (not saved)",
    description: "First line of the copied text",
  },
  textReason: {
    id: "sales.revision.textReason",
    defaultMessage: "Reason: {reason}",
    description: "Copied text line",
  },
  textField: {
    id: "sales.revision.textField",
    defaultMessage: "{label}: {value}",
    description: "Copied text line",
  },
  textLine: {
    id: "sales.revision.textLine",
    defaultMessage: "Line {n}: {description} — {quantity} × {price}{discount}",
    description: "Copied text line of a line item",
  },
  textDiscount: {
    id: "sales.revision.textDiscount",
    defaultMessage: ", discount {value}",
    description: "Copied text: a line discount",
  },
});
