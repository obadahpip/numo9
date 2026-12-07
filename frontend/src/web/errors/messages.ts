import { defineMessages } from "@/i18n";

/** Website error pages (Q-01-T20). */
export const errorMessages = defineMessages({
  notFoundTitle: {
    id: "web.errors.notFoundTitle",
    defaultMessage: "We couldn't find that page",
    description: "Website 404 heading",
  },
  notFoundBody: {
    id: "web.errors.notFoundBody",
    defaultMessage: "The link may be old or mistyped. Search the site or pick a page below.",
    description: "Website 404 body",
  },
  notFoundCode: {
    id: "web.errors.notFoundCode",
    defaultMessage: "Error 404",
    description: "Small label above the 404 heading",
  },
  search: {
    id: "web.errors.search",
    defaultMessage: "Search the Numo9 site",
    description: "Label of the 404 page search box",
  },
  searchHint: {
    id: "web.errors.searchHint",
    defaultMessage: "Type a word such as payroll, pricing or demo.",
    description: "Hint under the 404 search box",
  },
  results: {
    id: "web.errors.results",
    defaultMessage:
      "{count, plural, =0 {No page matches — try another word.} one {# page matches} other {# pages match}}",
    description: "Number of search results on the 404 page",
  },
  keyLinks: {
    id: "web.errors.keyLinks",
    defaultMessage: "Popular pages",
    description: "Heading of the key links on the 404 page",
  },
  serverTitle: {
    id: "web.errors.serverTitle",
    defaultMessage: "Something went wrong on our side",
    description: "Website 500 heading",
  },
  serverBody: {
    id: "web.errors.serverBody",
    defaultMessage:
      "It's not something you did. Try again in a moment, or go back to the home page.",
    description: "Website 500 body",
  },
  reference: {
    id: "web.errors.reference",
    defaultMessage: "Reference for support: {id}",
    description: "Error digest shown on the 500 page",
  },
  retry: { id: "web.errors.retry", defaultMessage: "Try again", description: "500 retry button" },
  home: { id: "web.errors.home", defaultMessage: "Home", description: "Link to the website home" },
});
