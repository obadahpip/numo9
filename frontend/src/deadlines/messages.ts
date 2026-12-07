import { defineMessages } from "@/i18n";

/** Deadline calendar (O-04-T14 … T17): views, filters, legend, side panel, mini-calendar. */
export const m = defineMessages({
  title: {
    id: "deadlines.title",
    defaultMessage: "Deadline calendar",
    description: "Heading of the practice's deadline calendar",
  },
  breadcrumb: {
    id: "deadlines.breadcrumb",
    defaultMessage: "Deadlines",
    description: "Breadcrumb and navigation label",
  },
  intro: {
    id: "deadlines.intro",
    defaultMessage:
      "Every filing and payment due date of the clients you work on, from their tax, payroll and engagement records. Due dates are 11:59 p.m. in each client's time zone.",
    description: "Explanation under the heading",
  },
  views: { id: "deadlines.view.label", defaultMessage: "View", description: "View switch name" },
  agenda: { id: "deadlines.view.agenda", defaultMessage: "Agenda", description: "View" },
  week: { id: "deadlines.view.week", defaultMessage: "Week", description: "View" },
  month: { id: "deadlines.view.month", defaultMessage: "Month", description: "View" },
  dates: {
    id: "deadlines.nav.label",
    defaultMessage: "Dates",
    description: "Accessible name of the previous / today / next buttons",
  },
  previous: { id: "deadlines.nav.previous", defaultMessage: "Previous", description: "Button" },
  next: { id: "deadlines.nav.next", defaultMessage: "Next", description: "Button" },
  today: { id: "deadlines.nav.today", defaultMessage: "Today", description: "Button" },
  rangeLabel: {
    id: "deadlines.nav.range",
    defaultMessage: "{from} to {to}",
    description: "The dates shown, e.g. 'Jul 1, 2026 to Jul 31, 2026'",
  },
  keys: {
    id: "deadlines.keys",
    defaultMessage:
      "Keyboard: ← and → previous and next dates, T today, M month, W week, A agenda, Enter opens a deadline, Esc closes it.",
    description: "Keyboard help under the calendar",
  },
  filters: { id: "deadlines.filter.label", defaultMessage: "Filters", description: "Group name" },
  filterClient: { id: "deadlines.filter.client", defaultMessage: "Client", description: "Filter" },
  allClients: {
    id: "deadlines.filter.allClients",
    defaultMessage: "All clients",
    description: "Filter option",
  },
  filterGroup: { id: "deadlines.filter.group", defaultMessage: "Group", description: "Filter" },
  allGroups: {
    id: "deadlines.filter.allGroups",
    defaultMessage: "All groups",
    description: "Filter option",
  },
  filterStaff: { id: "deadlines.filter.staff", defaultMessage: "Staff", description: "Filter" },
  everyone: {
    id: "deadlines.filter.everyone",
    defaultMessage: "Everyone",
    description: "Staff filter option: no staff filter",
  },
  me: {
    id: "deadlines.filter.me",
    defaultMessage: "My clients",
    description: "Staff filter option: the clients I serve",
  },
  filterType: { id: "deadlines.filter.type", defaultMessage: "Type", description: "Filter" },
  allTypes: {
    id: "deadlines.filter.allTypes",
    defaultMessage: "All types",
    description: "Filter option",
  },
  filterStatus: { id: "deadlines.filter.status", defaultMessage: "Status", description: "Filter" },
  allStatuses: {
    id: "deadlines.filter.allStatuses",
    defaultMessage: "All statuses",
    description: "Filter option",
  },
  legend: { id: "deadlines.legend.title", defaultMessage: "Legend", description: "Legend heading" },
  type_gst_hst_return: {
    id: "deadlines.type.gstHstReturn",
    defaultMessage: "GST/HST return",
    description: "Deadline type (CRA)",
  },
  type_gst_hst_payment: {
    id: "deadlines.type.gstHstPayment",
    defaultMessage: "GST/HST payment",
    description: "Deadline type (CRA)",
  },
  type_qst_return: {
    id: "deadlines.type.qstReturn",
    defaultMessage: "QST return",
    description: "Deadline type (Revenu Québec)",
  },
  type_qst_payment: {
    id: "deadlines.type.qstPayment",
    defaultMessage: "QST payment",
    description: "Deadline type (Revenu Québec)",
  },
  type_payroll_remittance: {
    id: "deadlines.type.payrollRemittance",
    defaultMessage: "Payroll remittance",
    description: "Deadline type: source deductions remittance",
  },
  type_corp_instalment: {
    id: "deadlines.type.corpInstalment",
    defaultMessage: "Corporate tax instalment",
    description: "Deadline type (CRA)",
  },
  type_corp_balance_due: {
    id: "deadlines.type.corpBalanceDue",
    defaultMessage: "Corporate tax balance due",
    description: "Deadline type (CRA)",
  },
  type_t2: {
    id: "deadlines.type.t2",
    defaultMessage: "T2 return",
    description: "Deadline type: T2 corporation income tax return",
  },
  type_t4: { id: "deadlines.type.t4", defaultMessage: "T4 slips", description: "Deadline type" },
  type_t4a: { id: "deadlines.type.t4a", defaultMessage: "T4A slips", description: "Deadline type" },
  type_t5: { id: "deadlines.type.t5", defaultMessage: "T5 slips", description: "Deadline type" },
  type_rl1: {
    id: "deadlines.type.rl1",
    defaultMessage: "RL-1 slips",
    description: "Deadline type (Revenu Québec)",
  },
  type_engagement: {
    id: "deadlines.type.engagement",
    defaultMessage: "Engagement",
    description: "Deadline type: a practice engagement's due date",
  },
  type_custom: {
    id: "deadlines.type.custom",
    defaultMessage: "Custom",
    description: "Deadline type: added by hand",
  },
  group_sales_tax: {
    id: "deadlines.legend.salesTax",
    defaultMessage: "GST/HST",
    description: "Legend entry",
  },
  group_qst: { id: "deadlines.legend.qst", defaultMessage: "QST", description: "Legend entry" },
  group_payroll: {
    id: "deadlines.legend.payroll",
    defaultMessage: "Payroll remittances",
    description: "Legend entry",
  },
  group_corporate: {
    id: "deadlines.legend.corporate",
    defaultMessage: "Corporate tax",
    description: "Legend entry",
  },
  group_slips: {
    id: "deadlines.legend.slips",
    defaultMessage: "Slips (T4, T4A, T5, RL-1)",
    description: "Legend entry",
  },
  group_engagement: {
    id: "deadlines.legend.engagement",
    defaultMessage: "Engagements",
    description: "Legend entry",
  },
  group_custom: {
    id: "deadlines.legend.custom",
    defaultMessage: "Custom",
    description: "Legend entry",
  },
  status_upcoming: {
    id: "deadlines.status.upcoming",
    defaultMessage: "Upcoming",
    description: "Deadline status",
  },
  status_due_soon: {
    id: "deadlines.status.dueSoon",
    defaultMessage: "Due soon",
    description: "Deadline status: within 14 days",
  },
  status_overdue: {
    id: "deadlines.status.overdue",
    defaultMessage: "Overdue",
    description: "Deadline status",
  },
  status_filed: {
    id: "deadlines.status.filed",
    defaultMessage: "Filed",
    description: "Deadline status",
  },
  status_paid: { id: "deadlines.status.paid", defaultMessage: "Paid", description: "Status" },
  atRisk: {
    id: "deadlines.risk.badge",
    defaultMessage: "At risk",
    description: "Risk badge on a deadline",
  },
  row: {
    id: "deadlines.row",
    defaultMessage: "{type}, {client}, due {date}, {status}",
    description: "Accessible name of a deadline",
  },
  rowLabel: {
    id: "deadlines.rowLabel",
    defaultMessage: "{client} · {label}",
    description: "A deadline's line: client and its account / period",
  },
  overdueGroup: {
    id: "deadlines.agenda.overdue",
    defaultMessage: "Overdue",
    description: "Agenda group of overdue deadlines",
  },
  todayGroup: {
    id: "deadlines.agenda.today",
    defaultMessage: "Today · {date}",
    description: "Agenda day heading for today",
  },
  more: {
    id: "deadlines.month.more",
    defaultMessage: "+{count} more",
    description: "Month cell: more deadlines than shown",
  },
  dayLabel: {
    id: "deadlines.month.day",
    defaultMessage:
      "{date}, {count, plural, =0 {no deadlines} one {# deadline} other {# deadlines}}",
    description: "Accessible name of a month or week day",
  },
  count: {
    id: "deadlines.count",
    defaultMessage:
      "{count, plural, =0 {No deadlines} one {# deadline} other {# deadlines}}, {overdue} overdue",
    description: "Summary above the calendar",
  },
  empty: {
    id: "deadlines.empty",
    defaultMessage: "No deadlines in these dates. Change the filters or the dates.",
    description: "Empty state",
  },
  loading: { id: "deadlines.loading", defaultMessage: "Loading deadlines…", description: "State" },
  loadFailed: {
    id: "deadlines.loadFailed",
    defaultMessage: "The deadlines couldn't load.",
    description: "Error state",
  },
  retry: { id: "deadlines.retry", defaultMessage: "Try again", description: "Button" },
  amount: {
    id: "deadlines.amount",
    defaultMessage: "Amount",
    description: "Column / field: the amount due",
  },
});
