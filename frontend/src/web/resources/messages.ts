import { defineMessages } from "@/i18n";

/** Resources (blog) list and article template (Q-01-T19) — frame copy; articles come from the CMS. */
export const resourcesMessages = defineMessages({
  title: {
    id: "web.resources.title",
    defaultMessage: "Resources",
    description: "Browser tab title and heading of the blog / guides list",
  },
  lead: {
    id: "web.resources.lead",
    defaultMessage:
      "Plain-language guides on Canadian bookkeeping, sales tax and payroll — and how Numo9 handles them.",
    description: "Intro of the resources list",
  },
  emptyTitle: {
    id: "web.resources.emptyTitle",
    defaultMessage: "The first guides are on the way",
    description: "Heading when no article is published yet",
  },
  emptyBody: {
    id: "web.resources.emptyBody",
    defaultMessage:
      "Meanwhile, the demo company shows every product with sample data — no sign-up needed.",
    description: "Text when no article is published yet",
  },
  openDemo: {
    id: "web.resources.openDemo",
    defaultMessage: "Try the demo",
    description: "Link from the empty resources list to the demo",
  },
  published: {
    id: "web.resources.published",
    defaultMessage: "Published {date}",
    description: "Article date line; {date} is a long date",
  },
  byline: {
    id: "web.resources.byline",
    defaultMessage: "By {author}",
    description: "Article author line",
  },
  publishedBy: {
    id: "web.resources.publishedBy",
    defaultMessage: "Published {date} · By {author}",
    description: "Article date and author line; {date} is a long date",
  },
  pagination: {
    id: "web.resources.pagination",
    defaultMessage: "Pages of articles",
    description: "Accessible name of the pagination navigation",
  },
  pageOf: {
    id: "web.resources.pageOf",
    defaultMessage: "Page {page} of {pages}",
    description: "Pagination position",
  },
  newer: {
    id: "web.resources.newer",
    defaultMessage: "Newer articles",
    description: "Pagination link to the previous page",
  },
  older: {
    id: "web.resources.older",
    defaultMessage: "Older articles",
    description: "Pagination link to the next page",
  },
  backToList: {
    id: "web.resources.backToList",
    defaultMessage: "All resources",
    description: "Link from an article back to the list",
  },
  breadcrumb: {
    id: "web.resources.breadcrumb",
    defaultMessage: "Breadcrumb",
    description: "Accessible name of the breadcrumb navigation",
  },
  ctaTitle: {
    id: "web.resources.ctaTitle",
    defaultMessage: "See it with your own books",
    description: "Call-to-action band heading under an article",
  },
  ctaBody: {
    id: "web.resources.ctaBody",
    defaultMessage: "30 days free, every product included. No card needed to start.",
    description: "Call-to-action band text under an article",
  },
  startTrial: {
    id: "web.resources.startTrial",
    defaultMessage: "Start free trial",
    description: "Call to action under an article",
  },
});
