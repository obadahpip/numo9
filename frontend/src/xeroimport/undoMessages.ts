import { defineMessages } from "@/i18n";

/** Move to Numo9 — undo an import before it is finalised (T-01-T48). */
export const um = defineMessages({
  title: {
    id: "xeroImport.undo.title",
    defaultMessage: "Undo this import",
    description: "Section heading and button",
  },
  explain: {
    id: "xeroImport.undo.explain",
    defaultMessage:
      "Everything the import wrote is reversed or removed: documents voided, journals reversed, opening balances taken out. Not possible once the import is finalised.",
    description: "What undo does",
  },
  reason: {
    id: "xeroImport.undo.reason",
    defaultMessage: "Why are you undoing it?",
    description: "Reason field label",
  },
  confirm: {
    id: "xeroImport.undo.confirm",
    defaultMessage: "Undo the import",
    description: "Confirm button",
  },
  done: {
    id: "xeroImport.undo.done",
    defaultMessage: "The import is undone. You can start a new one.",
    description: "Confirmation",
  },
  finalised: {
    id: "xeroImport.undo.finalised",
    defaultMessage: "This import is finalised: it can't be undone.",
    description: "Why the button is disabled",
  },
  refused: {
    id: "xeroImport.undo.refused",
    defaultMessage: "Not undone: {reason}",
    description: "Refusal",
  },
});
