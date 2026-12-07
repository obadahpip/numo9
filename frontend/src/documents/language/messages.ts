import { defineMessages } from "@/i18n";

/** Document language: renditions (X-02-T24) and the LanguageChip popover (X-02-T25). */
export const dlm = defineMessages({
  renditions: {
    id: "documents.language.renditions",
    defaultMessage: "Languages of this document",
    description: "Heading of the list of renditions (issue language + regenerated copies)",
  },
  original: {
    id: "documents.language.original",
    defaultMessage: "As issued",
    description: "Tag of rendition 1 (the language the document was issued in)",
  },
  regenerated: {
    id: "documents.language.regenerated",
    defaultMessage: "Regenerated",
    description: "Tag of a rendition made later in another language",
  },
  languageName: {
    id: "documents.language.name",
    defaultMessage:
      "{language, select, fr {French} bilingualEn {Bilingual (English first)} bilingualFr {Bilingual (French first)} other {English}}",
    description: "Name of a document language",
  },
  regenerateIn: {
    id: "documents.language.regenerateIn",
    defaultMessage:
      "Regenerate in {language, select, fr {French} bilingual {English and French} other {English}}",
    description: "Button: make a copy of the issued document in another language",
  },
  openPdf: {
    id: "documents.language.openPdf",
    defaultMessage: "Open PDF",
    description: "Link to a rendition's PDF",
  },
  regenerateDone: {
    id: "documents.language.regenerateDone",
    defaultMessage:
      "A copy in {language, select, fr {French} bilingual {English and French} other {English}} is ready. The original stays as issued.",
    description: "Status after regenerating",
  },
  regenerateFailed: {
    id: "documents.language.regenerateFailed",
    defaultMessage: "We couldn't make the copy. Try again.",
    description: "Error",
  },
  notIssued: {
    id: "documents.language.notIssued",
    defaultMessage: "Not issued yet: it prints in the contact's language.",
    description: "Shown instead of the renditions for a draft",
  },
  chipLabel: {
    id: "documents.language.chipLabel",
    defaultMessage: "Document language: {language}",
    description: "Accessible name of the LanguageChip; language = the language name",
  },
  changeForDocument: {
    id: "documents.language.changeForDocument",
    defaultMessage: "Change for this document",
    description: "Popover heading: choose the language of this document only",
  },
  changeHint: {
    id: "documents.language.changeHint",
    defaultMessage: "Only this document changes. The language is kept when the document is issued.",
    description: "Popover hint",
  },
  bilingual: {
    id: "documents.language.bilingual",
    defaultMessage: "Bilingual (English and French)",
    description: "Radio",
  },
  apply: { id: "documents.language.apply", defaultMessage: "Apply", description: "Button" },
  useContact: {
    id: "documents.language.useContact",
    defaultMessage: "Use the contact's language",
    description: "Button: drop the choice made for this document",
  },
  changed: {
    id: "documents.language.changed",
    defaultMessage: "Language changed for this document.",
    description: "Status",
  },
  changeFailed: {
    id: "documents.language.changeFailed",
    defaultMessage: "We couldn't change the language. Try again.",
    description: "Error",
  },
});
