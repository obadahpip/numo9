import { defineMessages } from "@/i18n";

/** Console → Leads (Q-02-T08). */
export const m = defineMessages({
  crumb: {
    id: "console.leads.crumb",
    defaultMessage: "Platform console · Leads",
    description: "Breadcrumb of the console's leads screen",
  },
  title: { id: "console.leads.title", defaultMessage: "Leads", description: "Screen heading" },
  intro: {
    id: "console.leads.intro",
    defaultMessage:
      "Enquiries from the website: contact, guided demo, accountant partnership and newsletter. Only Platform owners see them.",
    description: "Text under the heading",
  },
  export: {
    id: "console.leads.export",
    defaultMessage: "Export CSV",
    description: "Link: download the filtered list as CSV",
  },
  exportHint: {
    id: "console.leads.exportHint",
    defaultMessage: "The CSV holds exactly the leads of this filtered list.",
    description: "Hint next to the export link",
  },
  filters: {
    id: "console.leads.filters",
    defaultMessage: "Filter leads",
    description: "Filter form name",
  },
  type: { id: "console.leads.type", defaultMessage: "Type", description: "Filter and column" },
  status: {
    id: "console.leads.status",
    defaultMessage: "Status",
    description: "Filter and column",
  },
  province: {
    id: "console.leads.province",
    defaultMessage: "Province",
    description: "Filter and column",
  },
  search: {
    id: "console.leads.search",
    defaultMessage: "Name, email or company",
    description: "Search field label",
  },
  all: { id: "console.leads.all", defaultMessage: "All", description: "Filter option: no filter" },
  noProvince: {
    id: "console.leads.noProvince",
    defaultMessage: "None",
    description: "Filter option: lead without province",
  },
  apply: {
    id: "console.leads.apply",
    defaultMessage: "Apply",
    description: "Button: apply filters",
  },
  received: { id: "console.leads.received", defaultMessage: "Received", description: "Column" },
  person: { id: "console.leads.person", defaultMessage: "Name and email", description: "Column" },
  company: { id: "console.leads.company", defaultMessage: "Company", description: "Column" },
  source: { id: "console.leads.source", defaultMessage: "Source", description: "Column" },
  assigned: { id: "console.leads.assigned", defaultMessage: "Assigned to", description: "Column" },
  caption: {
    id: "console.leads.caption",
    defaultMessage: "Website leads, newest first",
    description: "Table caption (screen readers)",
  },
  statusFor: {
    id: "console.leads.statusFor",
    defaultMessage: "Status of the lead from {name}",
    description: "Accessible name of a row's status select",
  },
  assignFor: {
    id: "console.leads.assignFor",
    defaultMessage: "Assignee of the lead from {name}",
    description: "Accessible name of a row's assignee select",
  },
  nobody: { id: "console.leads.nobody", defaultMessage: "Nobody", description: "No assignee" },
  anonymised: {
    id: "console.leads.anonymised",
    defaultMessage: "Personal data removed",
    description: "Shown instead of a name for an anonymised lead",
  },
  showing: {
    id: "console.leads.showing",
    defaultMessage: "{count, plural, one {# lead} other {# leads}} · page {page} of {pages}",
    description: "Count under the table",
  },
  previous: { id: "console.leads.previous", defaultMessage: "Previous page", description: "Pager" },
  next: { id: "console.leads.next", defaultMessage: "Next page", description: "Pager" },
  empty: {
    id: "console.leads.empty",
    defaultMessage: "No leads",
    description: "Empty state title",
  },
  emptyBody: {
    id: "console.leads.emptyBody",
    defaultMessage: "No enquiry matches these filters yet.",
    description: "Empty state text",
  },
  loadFailed: {
    id: "console.leads.loadFailed",
    defaultMessage: "We couldn't load the leads.",
    description: "Error state",
  },
  retry: { id: "console.leads.retry", defaultMessage: "Try again", description: "Retry button" },
  saved: {
    id: "console.leads.saved",
    defaultMessage: "Lead from {name} updated.",
    description: "Announced after a status or assignee change",
  },
  saveFailed: {
    id: "console.leads.saveFailed",
    defaultMessage: "We couldn't update the lead from {name}. Try again.",
    description: "Error after a failed change",
  },
  typeContact: {
    id: "console.leads.typeContact",
    defaultMessage: "Contact",
    description: "Lead type",
  },
  typeDemo: {
    id: "console.leads.typeDemo",
    defaultMessage: "Guided demo",
    description: "Lead type",
  },
  typePartner: {
    id: "console.leads.typePartner",
    defaultMessage: "Partnership",
    description: "Lead type",
  },
  typeNewsletter: {
    id: "console.leads.typeNewsletter",
    defaultMessage: "Newsletter",
    description: "Lead type",
  },
  statusNew: { id: "console.leads.statusNew", defaultMessage: "New", description: "Lead status" },
  statusContacted: {
    id: "console.leads.statusContacted",
    defaultMessage: "Contacted",
    description: "Lead status",
  },
  statusQualified: {
    id: "console.leads.statusQualified",
    defaultMessage: "Qualified",
    description: "Lead status",
  },
  statusWon: { id: "console.leads.statusWon", defaultMessage: "Won", description: "Lead status" },
  statusLost: {
    id: "console.leads.statusLost",
    defaultMessage: "Lost",
    description: "Lead status",
  },
  statusSpam: {
    id: "console.leads.statusSpam",
    defaultMessage: "Spam",
    description: "Lead status",
  },
  messageLabel: {
    id: "console.leads.messageLabel",
    defaultMessage: "Message",
    description: "Disclosure showing the lead's message",
  },
});
