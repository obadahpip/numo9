import { defineMessages } from "@/i18n";

/** Tax ▸ Tax payments (G-09-T28 … T32). CRA / Revenu Québec terms in Canadian usage. */
export const tm = defineMessages({
  title: {
    id: "tax.payments.title",
    defaultMessage: "Tax payments",
    description: "Heading of Tax ▸ Tax payments (G-09)",
  },
  intro: {
    id: "tax.payments.intro",
    defaultMessage:
      "Pay GST/HST, QST, payroll source deductions and corporate tax instalments from Numo9, or record a payment made on the CRA or Revenu Québec site.",
    description: "Text under the Tax payments heading",
  },
  loading: {
    id: "tax.payments.loading",
    defaultMessage: "Loading tax payments…",
    description: "Live status while the obligations load",
  },
  loadFailed: {
    id: "tax.payments.loadFailed",
    defaultMessage: "Tax payments couldn't be loaded.",
    description: "Error state of the Tax payments screen",
  },
  retry: {
    id: "tax.payments.retry",
    defaultMessage: "Try again",
    description: "Button: reload after an error",
  },
  routeProvider: {
    id: "tax.payments.routeProvider",
    defaultMessage: "Sent through {provider}",
    description: "Route chip: payments go through a payment provider (its name)",
  },
  routeSandbox: {
    id: "tax.payments.routeSandbox",
    defaultMessage: "Sandbox — no money moves",
    description: "Chip beside the route when the provider is a sandbox",
  },
  routeBankFile: {
    id: "tax.payments.routeBankFile",
    defaultMessage: "Bank bill-payment file",
    description: "Route chip: payments go out as a bill-payment file uploaded to online banking",
  },
  routeAssisted: {
    id: "tax.payments.routeAssisted",
    defaultMessage: "Paid on the CRA or Revenu Québec site",
    description: "Route chip: the organisation pays on the agency's site and records it",
  },
  routeUnavailable: {
    id: "tax.payments.routeUnavailable",
    defaultMessage: "Payment provider unavailable — pay on the agency's site and record it",
    description: "Route chip when the configured provider can't be used",
  },
  routeSettings: {
    id: "tax.payments.routeSettings",
    defaultMessage: "Change how payments are sent",
    description: "Link to Settings ▸ Tax payment route",
  },
  tabsLabel: {
    id: "tax.payments.tabsLabel",
    defaultMessage: "Tax payments by status",
    description: "Accessible name of the Owing / Scheduled / In progress / Paid tabs",
  },
  tabOwing: { id: "tax.payments.tabOwing", defaultMessage: "Owing", description: "Tab" },
  tabScheduled: {
    id: "tax.payments.tabScheduled",
    defaultMessage: "Scheduled",
    description: "Tab",
  },
  tabInProgress: {
    id: "tax.payments.tabInProgress",
    defaultMessage: "In progress",
    description: "Tab",
  },
  tabPaid: { id: "tax.payments.tabPaid", defaultMessage: "Paid", description: "Tab" },
  filterKind: {
    id: "tax.payments.filterKind",
    defaultMessage: "Type",
    description: "Filter label: obligation type",
  },
  filterAccount: {
    id: "tax.payments.filterAccount",
    defaultMessage: "Program account",
    description: "Filter label: registration / program account",
  },
  filterStatus: {
    id: "tax.payments.filterStatus",
    defaultMessage: "Status",
    description: "Filter label: obligation status",
  },
  filterAll: {
    id: "tax.payments.filterAll",
    defaultMessage: "All",
    description: "Filter option: no filter",
  },
  totalOwing: {
    id: "tax.payments.totalOwing",
    defaultMessage: "Total owing: {amount}",
    description: "Sum of the balances of the obligations shown in the Owing tab",
  },
  dueGroup: {
    id: "tax.payments.dueGroup",
    defaultMessage: "Due {date}",
    description: "Heading of a group of obligation cards with the same due date",
  },
  programAccount: {
    id: "tax.payments.programAccount",
    defaultMessage: "Program account {number}",
    description: "Card line: the CRA / Revenu Québec program account",
  },
  period: {
    id: "tax.payments.period",
    defaultMessage: "Period {start} to {end}",
    description: "Card line: the reporting / remitting period",
  },
  balance: {
    id: "tax.payments.balance",
    defaultMessage: "Balance {amount}",
    description: "Card: what is still owing",
  },
  paidSoFar: {
    id: "tax.payments.paidSoFar",
    defaultMessage: "{paid} of {due} paid",
    description: "Card: a part payment",
  },
  returnNotFiled: {
    id: "tax.payments.returnNotFiled",
    defaultMessage: "Return not marked filed",
    description: "Chip: the GST/HST or QST return isn't marked filed (a warning, never a block)",
  },
  refundExpected: {
    id: "tax.payments.refundExpected",
    defaultMessage: "Refund expected: {amount}",
    description: "Card: a negative net tax — the agency owes the organisation, nothing to pay",
  },
  payAmount: {
    id: "tax.payments.payAmount",
    defaultMessage: "Pay {amount}",
    description: "Card button that opens the review of the payment (names the amount)",
  },
  recordAmount: {
    id: "tax.payments.recordAmount",
    defaultMessage: "Record payment of {amount}",
    description: "Card button on the assisted route: record a payment made on the agency's site",
  },
  inFlight: {
    id: "tax.payments.inFlight",
    defaultMessage: "Payment of {amount}: {status}",
    description: "Card line: the payment in progress with its status",
  },
  scheduledFor: {
    id: "tax.payments.scheduledFor",
    defaultMessage: "Scheduled for {date}",
    description: "Card line: a payment scheduled for a date",
  },
  openPayment: {
    id: "tax.payments.openPayment",
    defaultMessage: "Open payment",
    description: "Link from a card to its payment's detail",
  },
  selectObligation: {
    id: "tax.payments.selectObligation",
    defaultMessage: "Select {label}",
    description: "Accessible name of a card's checkbox (bulk schedule)",
  },
  selectedCount: {
    id: "tax.payments.selectedCount",
    defaultMessage: "{count, plural, one {# selected} other {# selected}}",
    description: "Bulk bar: how many obligations are selected",
  },
  scheduleSelected: {
    id: "tax.payments.scheduleSelected",
    defaultMessage: "Schedule for their due dates",
    description: "Bulk action: schedule each selected obligation's payment for its due date",
  },
  clearSelection: {
    id: "tax.payments.clearSelection",
    defaultMessage: "Clear selection",
    description: "Bulk bar button",
  },
  scheduleDone: {
    id: "tax.payments.scheduleDone",
    defaultMessage:
      "{done, plural, one {# payment scheduled} other {# payments scheduled}}{failed, plural, =0 {} one {, # not scheduled} other {, # not scheduled}}.",
    description: "Live status after the bulk schedule",
  },
  shortcutHint: {
    id: "tax.payments.shortcutHint",
    defaultMessage: "Tip: select one obligation and press P to pay it.",
    description: "Keyboard hint under the bulk bar",
  },
  emptyOwing: {
    id: "tax.payments.emptyOwing",
    defaultMessage: "Nothing owing right now.",
    description: "Positive empty state of the Owing tab",
  },
  emptyOwingNext: {
    id: "tax.payments.emptyOwingNext",
    defaultMessage: "Nothing owing right now. The next amount comes due {date}.",
    description: "Positive empty state naming the next due date",
  },
  emptyScheduled: {
    id: "tax.payments.emptyScheduled",
    defaultMessage: "No payments scheduled.",
    description: "Empty Scheduled tab",
  },
  emptyInProgress: {
    id: "tax.payments.emptyInProgress",
    defaultMessage: "No payments in progress.",
    description: "Empty In progress tab",
  },
  emptyPaid: {
    id: "tax.payments.emptyPaid",
    defaultMessage: "No paid obligations yet.",
    description: "Empty Paid tab",
  },
  gated: {
    id: "tax.payments.gated",
    defaultMessage:
      "{count, plural, one {# payroll obligation isn't} other {# payroll obligations aren't}} shown: {product} isn't in your package. It's included in {packages}.",
    description: "Explicit gate: payroll remittances need the Payroll product",
  },
  comparePackages: {
    id: "tax.payments.comparePackages",
    defaultMessage: "Compare packages",
    description: "Link to the package comparison",
  },
});

/** Obligation and payment status chips (one vocabulary, icon + word). */
export const sm = defineMessages({
  owing: { id: "tax.payments.status.owing", defaultMessage: "Owing", description: "Status" },
  partly_paid: {
    id: "tax.payments.status.partlyPaid",
    defaultMessage: "Partly paid",
    description: "Status",
  },
  paid: { id: "tax.payments.status.paid", defaultMessage: "Paid", description: "Status" },
  refund_expected: {
    id: "tax.payments.status.refundExpected",
    defaultMessage: "Refund expected",
    description: "Status",
  },
  nothing_owing: {
    id: "tax.payments.status.nothingOwing",
    defaultMessage: "Nothing owing",
    description: "Status",
  },
  scheduled: {
    id: "tax.payments.status.scheduled",
    defaultMessage: "Scheduled",
    description: "Payment status",
  },
  awaiting_approval: {
    id: "tax.payments.status.awaitingApproval",
    defaultMessage: "Awaiting approval",
    description: "Payment status",
  },
  initiated: {
    id: "tax.payments.status.initiated",
    defaultMessage: "Initiated",
    description: "Payment status",
  },
  submitted: {
    id: "tax.payments.status.submitted",
    defaultMessage: "Submitted",
    description: "Payment status",
  },
  confirmed: {
    id: "tax.payments.status.confirmed",
    defaultMessage: "Confirmed",
    description: "Payment status",
  },
  failed: {
    id: "tax.payments.status.failed",
    defaultMessage: "Failed",
    description: "Payment status",
  },
  cancelled: {
    id: "tax.payments.status.cancelled",
    defaultMessage: "Cancelled",
    description: "Payment status",
  },
  needs_review: {
    id: "tax.payments.status.needsReview",
    defaultMessage: "Needs review",
    description: "Payment status",
  },
});
