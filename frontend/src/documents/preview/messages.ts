import { defineMessages } from "@/i18n";

/** Settings › Document templates (X-02-T45): the EN/FR preview with Canadian sample data. */
export const tpm = defineMessages({
  title: {
    id: "documents.templates.title",
    defaultMessage: "Document templates",
    description: "Heading",
  },
  intro: {
    id: "documents.templates.intro",
    defaultMessage:
      "Each document prints in its customer's language. The same template is shown side by side in English and French, filled with Canadian sample data.",
    description: "Text under the heading",
  },
  kind: { id: "documents.templates.kind", defaultMessage: "Document", description: "Radio group" },
  invoice: { id: "documents.templates.invoice", defaultMessage: "Invoice", description: "Radio" },
  statement: {
    id: "documents.templates.statement",
    defaultMessage: "Statement",
    description: "Radio",
  },
  english: {
    id: "documents.templates.english",
    defaultMessage: "English — sample customer in Toronto, Ontario",
    description: "Heading of the English preview",
  },
  french: {
    id: "documents.templates.french",
    defaultMessage: "French — sample customer in Montréal, Quebec",
    description: "Heading of the French preview",
  },
  frameTitle: {
    id: "documents.templates.frameTitle",
    defaultMessage:
      "{language, select, fr {French} other {English}} preview of the {kind, select, statement {statement} other {invoice}}",
    description: "Accessible name of a preview frame",
  },
  loading: {
    id: "documents.templates.loading",
    defaultMessage: "Loading the preview…",
    description: "Status while the PDF loads",
  },
  failed: {
    id: "documents.templates.failed",
    defaultMessage: "The preview couldn't load.",
    description: "Error",
  },
});
