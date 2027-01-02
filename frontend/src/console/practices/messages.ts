/** Messages of Console → Practices. Kept out of the client screen so the server page can read the breadcrumb. */
import { defineMessages } from "@/i18n";

export const pm = defineMessages({
  crumb: {
    id: "console.practices.crumb",
    defaultMessage: "Platform console · Practices",
    description: "Breadcrumb of the console's practices page",
  },
  title: { id: "console.practices.title", defaultMessage: "Practices", description: "Heading" },
  search: { id: "console.practices.search", defaultMessage: "Name", description: "Filter label" },
  summary: {
    id: "console.practices.summary",
    defaultMessage: "{count, plural, one {# practice} other {# practices}}",
    description: "Result count",
  },
  name: { id: "console.practices.name", defaultMessage: "Practice", description: "Column" },
  staff: { id: "console.practices.staff", defaultMessage: "Staff", description: "Column" },
  clients: {
    id: "console.practices.clients",
    defaultMessage: "Client organisations",
    description: "Column: organisations the practice actively serves",
  },
  created: { id: "console.practices.created", defaultMessage: "Created", description: "Column" },
  empty: {
    id: "console.practices.empty",
    defaultMessage: "No practice matches",
    description: "Empty state",
  },
  loadFailed: {
    id: "console.practices.loadFailed",
    defaultMessage: "The practices couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "console.practices.retry", defaultMessage: "Try again", description: "Retry" },
  previous: { id: "console.practices.previous", defaultMessage: "Previous", description: "Pager" },
  next: { id: "console.practices.next", defaultMessage: "Next", description: "Pager" },
  pageOf: {
    id: "console.practices.pageOf",
    defaultMessage: "Page {page, number} of {pages, number}",
    description: "Pager",
  },
});
