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
});
