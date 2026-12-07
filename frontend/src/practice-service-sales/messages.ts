import { defineMessages } from "@/i18n";

/** The practice's service sales (P-03-T10, wireframe p03-623). */
export const m = defineMessages({
  title: {
    id: "practiceServiceSales.title",
    defaultMessage: "Service sales",
    description: "Heading of the practice's list of services bought in the portal",
  },
  intro: {
    id: "practiceServiceSales.intro",
    defaultMessage:
      "What your clients bought in the portal, with the invoice, engagement and their bill.",
    description: "Explanation under the heading",
  },
  statusFilter: {
    id: "practiceServiceSales.statusFilter",
    defaultMessage: "Status",
    description: "Label of the status filter",
  },
  allStatuses: {
    id: "practiceServiceSales.allStatuses",
    defaultMessage: "All",
    description: "Status filter: every status",
  },
  statusOpen: {
    id: "practiceServiceSales.status.open",
    defaultMessage: "Waiting for payment",
    description: "Status filter",
  },
  statusProcessing: {
    id: "practiceServiceSales.status.processing",
    defaultMessage: "Payment pending",
    description: "Status filter",
  },
  statusFulfilled: {
    id: "practiceServiceSales.status.fulfilled",
    defaultMessage: "Paid",
    description: "Status filter",
  },
  statusFailed: {
    id: "practiceServiceSales.status.failed",
    defaultMessage: "Payment failed",
    description: "Status filter",
  },
  statusExpired: {
    id: "practiceServiceSales.status.expired",
    defaultMessage: "Checkout expired",
    description: "Status filter",
  },
  loading: {
    id: "practiceServiceSales.loading",
    defaultMessage: "Loading sales…",
    description: "Loading",
  },
  loadError: {
    id: "practiceServiceSales.loadError",
    defaultMessage: "The sales couldn't be loaded. Try again in a moment.",
    description: "Load failed",
  },
  empty: {
    id: "practiceServiceSales.empty",
    defaultMessage:
      'No sales yet. Clients buy services you mark "Clients can buy it in the portal".',
    description: "No purchases",
  },
  colDate: { id: "practiceServiceSales.col.date", defaultMessage: "Date", description: "Column" },
  colClient: {
    id: "practiceServiceSales.col.client",
    defaultMessage: "Client",
    description: "Column",
  },
  colService: {
    id: "practiceServiceSales.col.service",
    defaultMessage: "Service",
    description: "Column",
  },
  colTotal: {
    id: "practiceServiceSales.col.total",
    defaultMessage: "Total",
    description: "Column",
  },
  colStatus: {
    id: "practiceServiceSales.col.status",
    defaultMessage: "Status",
    description: "Column",
  },
  colInvoice: {
    id: "practiceServiceSales.col.invoice",
    defaultMessage: "Invoice",
    description: "Column",
  },
  colEngagement: {
    id: "practiceServiceSales.col.engagement",
    defaultMessage: "Engagement",
    description: "Column",
  },
  colBill: {
    id: "practiceServiceSales.col.bill",
    defaultMessage: "Client's bill",
    description: "Column",
  },
  none: { id: "practiceServiceSales.none", defaultMessage: "—", description: "Empty cell" },
  billRecorded: {
    id: "practiceServiceSales.bill.recorded",
    defaultMessage: "Recorded",
    description: "Client's bill recorded, number hidden",
  },
  billDisabled: {
    id: "practiceServiceSales.bill.disabled",
    defaultMessage: "Skipped (client's setting)",
    description: "Client's bill",
  },
  billNoAccounting: {
    id: "practiceServiceSales.bill.noAccounting",
    defaultMessage: "Skipped (no Accounting)",
    description: "Client's bill",
  },
});
