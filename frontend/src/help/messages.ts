import { defineMessages } from "@/i18n";

export const m = defineMessages({
  button: { id: "help.button", defaultMessage: "Help", description: "Top bar button opening Help" },
  title: { id: "help.title", defaultMessage: "Help", description: "Title of the Help panel" },
  close: { id: "help.close", defaultMessage: "Close", description: "Close the Help panel" },
  searchLabel: {
    id: "help.searchLabel",
    defaultMessage: "Search the guides",
    description: "Label of the Help panel's search box",
  },
  searchHint: {
    id: "help.searchHint",
    defaultMessage: "For example: lock date, revise an invoice, pay run",
    description: "Hint under the Help search box",
  },
  loading: {
    id: "help.loading",
    defaultMessage: "Loading the guides…",
    description: "While the guides index loads",
  },
  results: {
    id: "help.results",
    defaultMessage: "{count, plural, =0 {No section matches} one {# section} other {# sections}}",
    description: "Live count of Help search results",
  },
  noResults: {
    id: "help.noResults",
    defaultMessage: "Nothing matches “{query}”. Try fewer or different words.",
    description: "Help search found nothing",
  },
  start: {
    id: "help.start",
    defaultMessage: "Type what you want to do. Guides open on the documentation site in a new tab.",
    description: "Help panel before any search",
  },
  systemStatus: {
    id: "help.systemStatus",
    defaultMessage: "System status",
    description: "Help panel link to the Numo9 status page",
  },
  allGuides: {
    id: "help.allGuides",
    defaultMessage: "All guides",
    description: "Link to the guides home on the documentation site",
  },
  training: {
    id: "help.training",
    defaultMessage: "Training videos",
    description: "Link from the Help panel to Help › Training",
  },
  apiDocs: {
    id: "help.apiDocs",
    defaultMessage: "API documentation",
    description: "Link from the Help panel to the developer portal",
  },
  newTab: {
    id: "help.newTab",
    defaultMessage: "(opens in a new tab)",
    description: "Screen-reader suffix of links that open a new tab",
  },
  settingsLink: {
    id: "help.settingsLink",
    defaultMessage: "Help with this page",
    description: "Link on a settings page to its section of the admin guide",
  },
});
