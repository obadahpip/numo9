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
});
