import { defineMessages } from "@/i18n";

/** Invoice revisions (D-03b-T18…T23): revision mode, confirmation, history, diff, conflict. */
export const rm = defineMessages({
  edit: {
    id: "sales.revision.edit",
    defaultMessage: "Edit",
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
});
