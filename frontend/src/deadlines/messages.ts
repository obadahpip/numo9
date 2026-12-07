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
  dayGroup: {
    id: "deadlines.agenda.day",
    defaultMessage: "{date}",
    description: "Agenda day heading (the date)",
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
  close: { id: "deadlines.panel.close", defaultMessage: "Close", description: "Button" },
  facts: {
    id: "deadlines.panel.facts",
    defaultMessage: "Details",
    description: "Side panel: the deadline's facts",
  },
  factClient: { id: "deadlines.panel.client", defaultMessage: "Client", description: "Field" },
  factAccount: {
    id: "deadlines.panel.account",
    defaultMessage: "Program account",
    description: "Field: CRA / Revenu Québec account",
  },
  factPeriod: { id: "deadlines.panel.period", defaultMessage: "Period", description: "Field" },
  periodRange: {
    id: "deadlines.panel.periodRange",
    defaultMessage: "{from} to {to}",
    description: "A period",
  },
  factDue: { id: "deadlines.panel.due", defaultMessage: "Due", description: "Field" },
  dueAt: {
    id: "deadlines.panel.dueAt",
    defaultMessage: "{date}, 11:59 p.m. ({zone})",
    description: "Due date and time in the client's time zone",
  },
  factRolled: {
    id: "deadlines.panel.rolled",
    defaultMessage: "Moved from",
    description: "Field: the date before the weekend / holiday roll",
  },
  rolledWhy: {
    id: "deadlines.panel.rolledWhy",
    defaultMessage: "{date} — {reasons}: due the next business day",
    description: "Why the due date moved",
  },
  weekend: {
    id: "deadlines.panel.weekend",
    defaultMessage: "weekend",
    description: "Roll reason",
  },
  holidaysUnchecked: {
    id: "deadlines.panel.holidaysUnchecked",
    defaultMessage: "Holidays not checked for this year: weekends only.",
    description: "No holiday calendar for the year",
  },
  factSource: { id: "deadlines.panel.source", defaultMessage: "Source", description: "Field" },
  derivedSource: {
    id: "deadlines.panel.derived",
    defaultMessage: "From the client's records: change it at its source.",
    description: "A derived deadline is read-only",
  },
  customSource: {
    id: "deadlines.panel.customSource",
    defaultMessage: "Added by hand: you can change or delete it.",
    description: "A custom deadline",
  },
  riskTitle: { id: "deadlines.panel.risk", defaultMessage: "Risk", description: "Section" },
  risk_overdue: {
    id: "deadlines.risk.overdue",
    defaultMessage: "The due date has passed.",
    description: "Risk reason",
  },
  risk_due_within_7_days: {
    id: "deadlines.risk.dueWithin7Days",
    defaultMessage: "Due within 7 days.",
    description: "Risk reason",
  },
  risk_not_started: {
    id: "deadlines.risk.notStarted",
    defaultMessage: "Work not started: no return prepared or payment scheduled.",
    description: "Risk reason",
  },
  actions: { id: "deadlines.panel.actions", defaultMessage: "Actions", description: "Section" },
  openReturn: {
    id: "deadlines.action.openReturn",
    defaultMessage: "Open return",
    description: "Action: the return or slips screen",
  },
  pay: {
    id: "deadlines.action.pay",
    defaultMessage: "Pay",
    description: "Action: pay through tax payments",
  },
  openEngagement: {
    id: "deadlines.action.openEngagement",
    defaultMessage: "Open engagement",
    description: "Action",
  },
  openSource: {
    id: "deadlines.action.openSource",
    defaultMessage: "Open the record",
    description: "Action: the screen the deadline comes from",
  },
  editTitle: { id: "deadlines.custom.title", defaultMessage: "Title", description: "Field" },
  editDate: { id: "deadlines.custom.date", defaultMessage: "Due date", description: "Field" },
  editNote: { id: "deadlines.custom.note", defaultMessage: "Note", description: "Field" },
  save: { id: "deadlines.custom.save", defaultMessage: "Save", description: "Button" },
  remove: { id: "deadlines.custom.delete", defaultMessage: "Delete", description: "Button" },
  failed: {
    id: "deadlines.failed",
    defaultMessage: "That didn't work. Try again.",
    description: "Error",
  },
  add: {
    id: "deadlines.custom.add",
    defaultMessage: "Add a deadline",
    description: "Button: a custom deadline entry",
  },
  addTitle: {
    id: "deadlines.custom.addTitle",
    defaultMessage: "Add a custom deadline",
    description: "Dialog title",
  },
  cancel: { id: "deadlines.custom.cancel", defaultMessage: "Cancel", description: "Button" },
  chooseClient: {
    id: "deadlines.custom.chooseClient",
    defaultMessage: "Choose a client",
    description: "Placeholder option",
  },
  feedTitle: {
    id: "deadlines.ical.title",
    defaultMessage: "My calendar feed (iCal)",
    description: "Section heading",
  },
  feedIntro: {
    id: "deadlines.ical.intro",
    defaultMessage:
      "Subscribe from Outlook, Google or Apple Calendar. Read-only, and only your clients. Anyone with the link can read it: revoke it if it leaks.",
    description: "Explanation of the iCal feed",
  },
  feedNone: {
    id: "deadlines.ical.none",
    defaultMessage: "No feed yet.",
    description: "No live feed",
  },
  feedLive: {
    id: "deadlines.ical.live",
    defaultMessage: "A feed ending in …{hint} is live since {date}.",
    description: "Feed status",
  },
  feedCreate: {
    id: "deadlines.ical.create",
    defaultMessage: "Create a feed link",
    description: "Button",
  },
  feedReplace: {
    id: "deadlines.ical.replace",
    defaultMessage: "Revoke and create a new link",
    description: "Button",
  },
  feedRevoke: {
    id: "deadlines.ical.revoke",
    defaultMessage: "Revoke the link",
    description: "Button",
  },
  feedUrl: {
    id: "deadlines.ical.url",
    defaultMessage: "Your feed link (shown once — copy it now)",
    description: "Label of the new link",
  },
  feedRevoked: {
    id: "deadlines.ical.revoked",
    defaultMessage: "The link is revoked.",
    description: "Confirmation",
  },
  miniTitle: {
    id: "deadlines.mini.title",
    defaultMessage: "Deadlines this month",
    description: "Mini-calendar widget: accessible name of the month grid",
  },
  miniPrevious: {
    id: "deadlines.mini.previous",
    defaultMessage: "Previous month",
    description: "Button",
  },
  miniNext: { id: "deadlines.mini.next", defaultMessage: "Next month", description: "Button" },
  miniNextDue: {
    id: "deadlines.mini.nextDue",
    defaultMessage: "Next due",
    description: "Heading of the next deadlines under the grid",
  },
  miniDay: {
    id: "deadlines.mini.day",
    defaultMessage: "On {date}",
    description: "Heading of a chosen day's deadlines",
  },
  miniLine: {
    id: "deadlines.mini.line",
    defaultMessage: "{type} · {date}",
    description: "A deadline in the widget's list",
  },
  miniEmpty: {
    id: "deadlines.mini.empty",
    defaultMessage: "Nothing due in the next three months. You're all caught up.",
    description: "Widget empty state",
  },
});
