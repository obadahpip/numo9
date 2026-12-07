import { defineMessages } from "@/i18n";

/** Console › Translations (X-01-T23). */
export const m = defineMessages({
  crumb: {
    id: "console.translations.crumb",
    defaultMessage: "Translations",
    description: "Breadcrumb / nav label of the translator workbench",
  },
  title: {
    id: "console.translations.title",
    defaultMessage: "Translations",
    description: "Page heading",
  },
  intro: {
    id: "console.translations.intro",
    defaultMessage:
      "Every message of Numo9 with its English source and its French text. Saving sends the French to the translation server, which adds it to the next catalogue update for review.",
    description: "Text under the heading",
  },
  surface: {
    id: "console.translations.surface",
    defaultMessage: "Catalogue",
    description: "Select label",
  },
  surfaceFrontend: {
    id: "console.translations.surfaceFrontend",
    defaultMessage: "Web app and website",
    description: "Catalogue option (frontend ICU messages)",
  },
  surfaceBackend: {
    id: "console.translations.surfaceBackend",
    defaultMessage: "API, emails and PDFs",
    description: "Catalogue option (backend gettext messages)",
  },
  search: {
    id: "console.translations.search",
    defaultMessage: "Search keys and text",
    description: "Search field label",
  },
  statusFilter: {
    id: "console.translations.statusFilter",
    defaultMessage: "Status",
    description: "Group label of the status filter",
  },
  all: {
    id: "console.translations.all",
    defaultMessage: "All",
    description: "Status filter: every status",
  },
  missing: {
    id: "console.translations.missing",
    defaultMessage: "Missing ({count, number})",
    description: "Status filter with its count",
  },
  needsReview: {
    id: "console.translations.needsReview",
    defaultMessage: "Needs review ({count, number})",
    description: "Status filter: English changed since the French was written",
  },
  translated: {
    id: "console.translations.translated",
    defaultMessage: "Translated ({count, number})",
    description: "Status filter with its count",
  },
  approved: {
    id: "console.translations.approved",
    defaultMessage: "Approved ({count, number})",
    description: "Status filter with its count",
  },
  statusMissing: {
    id: "console.translations.statusMissing",
    defaultMessage: "Missing",
    description: "Row status",
  },
  statusNeedsReview: {
    id: "console.translations.statusNeedsReview",
    defaultMessage: "Needs review",
    description: "Row status",
  },
  statusTranslated: {
    id: "console.translations.statusTranslated",
    defaultMessage: "Translated",
    description: "Row status",
  },
  statusApproved: {
    id: "console.translations.statusApproved",
    defaultMessage: "Approved",
    description: "Row status",
  },
  colKey: {
    id: "console.translations.colKey",
    defaultMessage: "Key",
    description: "Column header",
  },
  colEnglish: {
    id: "console.translations.colEnglish",
    defaultMessage: "English",
    description: "Column header",
  },
  colFrench: {
    id: "console.translations.colFrench",
    defaultMessage: "French",
    description: "Column header",
  },
  colStatus: {
    id: "console.translations.colStatus",
    defaultMessage: "Status",
    description: "Column header",
  },
  empty: {
    id: "console.translations.empty",
    defaultMessage: "No message matches these filters.",
    description: "Empty list",
  },
  shown: {
    id: "console.translations.shown",
    defaultMessage: "{shown, number} of {count, number} messages",
    description: "Count under the list",
  },
  more: {
    id: "console.translations.more",
    defaultMessage: "Show more",
    description: "Load the next page",
  },
  editor: {
    id: "console.translations.editor",
    defaultMessage: "Edit the French",
    description: "Editor panel heading",
  },
  englishSource: {
    id: "console.translations.englishSource",
    defaultMessage: "English source",
    description: "Label",
  },
  frenchText: {
    id: "console.translations.frenchText",
    defaultMessage: "French (Canada)",
    description: "Textarea label",
  },
  approve: {
    id: "console.translations.approve",
    defaultMessage: "Approved by the glossary reviewer",
    description: "Checkbox: save as approved",
  },
  screenshot: {
    id: "console.translations.screenshot",
    defaultMessage: "See where it appears (screenshot)",
    description: "Link to the screenshot of the key in the translation server",
  },
  noScreenshot: {
    id: "console.translations.noScreenshot",
    defaultMessage: "No screenshot yet.",
    description: "When the key has no screenshot context",
  },
  hints: {
    id: "console.translations.hints",
    defaultMessage: "Glossary",
    description: "Heading of the glossary hints",
  },
  save: {
    id: "console.translations.save",
    defaultMessage: "Save",
    description: "Save button (Ctrl+Enter)",
  },
  saving: {
    id: "console.translations.saving",
    defaultMessage: "Saving…",
    description: "Save button while busy",
  },
  saved: {
    id: "console.translations.saved",
    defaultMessage: "Saved to the translation server. It arrives with the next catalogue update.",
    description: "Status after a save",
  },
  shortcuts: {
    id: "console.translations.shortcuts",
    defaultMessage: "J / K: next / previous message · Ctrl+Enter: save",
    description: "Keyboard hint",
  },
  pick: {
    id: "console.translations.pick",
    defaultMessage: "Choose a message in the list to edit its French.",
    description: "Editor placeholder before a row is chosen",
  },
  loadFailed: {
    id: "console.translations.loadFailed",
    defaultMessage: "The messages couldn't be loaded.",
    description: "Error state",
  },
  retry: {
    id: "console.translations.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  saveFailed: {
    id: "console.translations.saveFailed",
    defaultMessage: "The French couldn't be saved. Try again.",
    description: "Error when the save fails without an explanation",
  },
});
