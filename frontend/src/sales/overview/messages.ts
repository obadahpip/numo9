import { defineMessages, type MessageDescriptor } from "@/i18n";

/** The sales overview (D-09-T07). */
export const som = defineMessages({
  title: { id: "sales.overview.title", defaultMessage: "Sales overview", description: "Heading" },
  intro: {
    id: "sales.overview.intro",
    defaultMessage:
      "Invoices you've drafted, what's waiting for approval and what customers owe you.",
    description: "Line under the heading",
  },
  newInvoice: {
    id: "sales.overview.newInvoice",
    defaultMessage: "New invoice",
    description: "Button",
  },
  allInvoices: {
    id: "sales.overview.allInvoices",
    defaultMessage: "View all invoices",
    description: "Link to the invoices list",
  },
  tile: {
    id: "sales.overview.tile",
    defaultMessage: "{label}: {count, plural, one {# invoice} other {# invoices}}, {amount}",
    description: "Accessible name of a status tile (count and amount)",
  },
  tilesCard: {
    id: "sales.overview.tilesCard",
    defaultMessage: "Invoices by status",
    description: "Name of the status tiles (in their error message)",
  },
  agingCard: {
    id: "sales.overview.agingCard",
    defaultMessage: "Money coming in",
    description: "Card heading: what customers owe, by age",
  },
  agingChart: {
    id: "sales.overview.agingChart",
    defaultMessage: "Money coming in by age: {total} owed",
    description: "Accessible name of the aging bar",
  },
  agingEmpty: {
    id: "sales.overview.agingEmpty",
    defaultMessage: "Nothing owed — every approved invoice is paid.",
    description: "Aging bar with no open invoice",
  },
  customersCard: {
    id: "sales.overview.customersCard",
    defaultMessage: "Customers owing the most",
    description: "Card heading",
  },
  customersEmpty: {
    id: "sales.overview.customersEmpty",
    defaultMessage: "No customer owes you anything right now.",
    description: "Empty top-customers card",
  },
  customerOverdue: {
    id: "sales.overview.customerOverdue",
    defaultMessage: "{amount} overdue",
    description: "Under a customer's balance",
  },
  customerInvoices: {
    id: "sales.overview.customerInvoices",
    defaultMessage: "{count, plural, one {# open invoice} other {# open invoices}}",
    description: "Under a customer's name",
  },
  quotesCard: {
    id: "sales.overview.quotesCard",
    defaultMessage: "Quotes",
    description: "Card heading",
  },
  quotesAll: {
    id: "sales.overview.quotesAll",
    defaultMessage: "View all quotes",
    description: "Link to the quotes list",
  },
  quotesEmpty: {
    id: "sales.overview.quotesEmpty",
    defaultMessage: "No quotes yet. Send one before you invoice to agree on the price.",
    description: "Empty quotes card",
  },
  quoteRow: {
    id: "sales.overview.quoteRow",
    defaultMessage: "{count, plural, one {# quote} other {# quotes}}",
    description: "Count of quotes of one status",
  },
  asOf: {
    id: "sales.overview.asOf",
    defaultMessage: "Overdue means due before {date}.",
    description: "Footnote: the organisation's today",
  },
  emptyTitle: {
    id: "sales.overview.emptyTitle",
    defaultMessage: "No invoices yet",
    description: "Empty organisation",
  },
  emptyBody: {
    id: "sales.overview.emptyBody",
    defaultMessage:
      "Create your first invoice: add the customer, what you sold and the tax code. Approve it to post it to your books, then email it.",
    description: "Empty organisation",
  },
});

export const TILE_LABEL: Record<string, MessageDescriptor> = defineMessages({
  draft: { id: "sales.overview.status.draft", defaultMessage: "Draft", description: "Status tile" },
  awaiting_approval: {
    id: "sales.overview.status.awaitingApproval",
    defaultMessage: "Awaiting approval",
    description: "Status tile",
  },
  awaiting_payment: {
    id: "sales.overview.status.awaitingPayment",
    defaultMessage: "Awaiting payment",
    description: "Status tile (approved, sent and partially paid invoices)",
  },
  overdue: {
    id: "sales.overview.status.overdue",
    defaultMessage: "Overdue",
    description: "Status tile",
  },
});

export const AGING_LABEL: Record<string, MessageDescriptor> = defineMessages({
  current: {
    id: "sales.overview.aging.current",
    defaultMessage: "Current",
    description: "Aging bucket: not due yet",
  },
  "1_30": {
    id: "sales.overview.aging.days1to30",
    defaultMessage: "1–30 days",
    description: "Aging bucket: days past due",
  },
  "31_60": {
    id: "sales.overview.aging.days31to60",
    defaultMessage: "31–60 days",
    description: "Aging bucket",
  },
  "61_90": {
    id: "sales.overview.aging.days61to90",
    defaultMessage: "61–90 days",
    description: "Aging bucket",
  },
  over_90: {
    id: "sales.overview.aging.over90",
    defaultMessage: "Over 90 days",
    description: "Aging bucket",
  },
});
