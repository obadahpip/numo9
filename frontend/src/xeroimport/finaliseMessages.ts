import { defineMessages } from "@/i18n";

/** Move to Numo9 — finalise (T-01-T49), wireframe 707. */
export const fnm = defineMessages({
  checklist: {
    id: "xeroImport.finalise.checklist",
    defaultMessage: "Before you finalise",
    description: "Checklist heading",
  },
  ok: {
    id: "xeroImport.finalise.ok",
    defaultMessage: "Done: {message}",
    description: "A met precondition",
  },
  notOk: {
    id: "xeroImport.finalise.notOk",
    defaultMessage: "To do: {message}",
    description: "A failed precondition",
  },
  confirmLabel: {
    id: "xeroImport.finalise.confirmLabel",
    defaultMessage: "Type {name} to confirm",
    description: "Typed confirmation label",
  },
  explain: {
    id: "xeroImport.finalise.explain",
    defaultMessage:
      "Finalising locks every module up to the day before your conversion date. The import can't be undone after this.",
    description: "What finalising does",
  },
  button: {
    id: "xeroImport.finalise.button",
    defaultMessage: "Finalise",
    description: "Button",
  },
  done: {
    id: "xeroImport.finalise.done",
    defaultMessage: "Finalised. Locked up to {date}: {modules}.",
    description: "Confirmation with the locks set",
  },
  refused: {
    id: "xeroImport.finalise.refused",
    defaultMessage: "Not finalised: {reason}",
    description: "Refusal",
  },
});
