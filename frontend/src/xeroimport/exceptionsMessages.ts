import { defineMessages } from "@/i18n";

/** Move to Numo9 — exceptions after the import (T-01-T47). */
export const em = defineMessages({
  title: {
    id: "xeroImport.exceptions.title",
    defaultMessage: "Exceptions found after the import",
    description: "Section heading",
  },
  check: {
    id: "xeroImport.exceptions.check",
    defaultMessage: "Verify again",
    description: "Button: run the exceptions check",
  },
  none: {
    id: "xeroImport.exceptions.none",
    defaultMessage: "No exceptions: nothing looks wrong in the imported books.",
    description: "Empty state",
  },
  critical: {
    id: "xeroImport.exceptions.critical",
    defaultMessage: "Critical",
    description: "Severity badge",
  },
  warning: {
    id: "xeroImport.exceptions.warning",
    defaultMessage: "Warning",
    description: "Severity badge",
  },
  info: {
    id: "xeroImport.exceptions.info",
    defaultMessage: "Info",
    description: "Severity badge",
  },
  item: {
    id: "xeroImport.exceptions.item",
    defaultMessage: "{rule} — {subject}",
    description: "An exception's heading",
  },
  draftFix: {
    id: "xeroImport.exceptions.draftFix",
    defaultMessage: "Create draft correcting journal",
    description: "Button",
  },
  drafted: {
    id: "xeroImport.exceptions.drafted",
    defaultMessage: "Draft journal created: review and post it in Journals.",
    description: "Confirmation",
  },
  refused: {
    id: "xeroImport.exceptions.refused",
    defaultMessage: "No draft made: {reason}",
    description: "Refusal",
  },
});
