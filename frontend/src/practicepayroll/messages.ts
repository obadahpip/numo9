import { defineMessages } from "@/i18n";

/** Practice payroll overview (N-10-T06, wireframe n10-510). */
export const m = defineMessages({
  crumb: {
    id: "payroll.practice.crumb",
    defaultMessage: "Payroll",
    description: "Breadcrumb of the practice payroll page",
  },
  title: {
    id: "payroll.practice.title",
    defaultMessage: "Payroll",
    description: "Heading of the practice payroll page (organisations the person runs payroll for)",
  },
  intro: {
    id: "payroll.practice.intro",
    defaultMessage: "Organisations you run payroll for · today {date}",
    description: "Text beside the heading",
  },
  loading: {
    id: "payroll.practice.loading",
    defaultMessage: "Loading payroll for your organisations…",
    description: "Busy",
  },
  loadFailed: {
    id: "payroll.practice.loadFailed",
    defaultMessage: "Payroll didn't load",
    description: "Whole-page error",
  },
  loadFailedBody: {
    id: "payroll.practice.loadFailedBody",
    defaultMessage: "Your connection may have dropped. Try again.",
    description: "Whole-page error text",
  },
  retry: { id: "payroll.practice.retry", defaultMessage: "Try again", description: "Button" },
  figureDue: {
    id: "payroll.practice.figureDue",
    defaultMessage: "Payroll due in {days} days",
    description: "Figure: organisations whose next pay date is within the window, or overdue",
  },
  figureOverdue: {
    id: "payroll.practice.figureOverdue",
    defaultMessage: "Overdue",
    description: "Figure: organisations with a pay date passed and no posted run",
  },
  figureAwaiting: {
    id: "payroll.practice.figureAwaiting",
    defaultMessage: "Awaiting approval",
    description: "Figure: organisations whose run waits for approval",
  },
  figureRemittances: {
    id: "payroll.practice.figureRemittances",
    defaultMessage: "Remittances due",
    description: "Figure: organisations with a source-deduction remittance due or overdue",
  },
  filters: {
    id: "payroll.practice.filters",
    defaultMessage: "Show",
    description: "Label of the filter chips",
  },
  filterAll: { id: "payroll.practice.filterAll", defaultMessage: "All", description: "Filter" },
  filterAttention: {
    id: "payroll.practice.filterAttention",
    defaultMessage: "Needs attention",
    description: "Filter: payroll or a remittance due (the practice home tile's list)",
  },
  filterDue: { id: "payroll.practice.filterDue", defaultMessage: "Due", description: "Filter" },
  filterOverdue: {
    id: "payroll.practice.filterOverdue",
    defaultMessage: "Overdue",
    description: "Filter",
  },
  filterAwaiting: {
    id: "payroll.practice.filterAwaiting",
    defaultMessage: "Awaiting approval",
    description: "Filter",
  },
  filterRemittances: {
    id: "payroll.practice.filterRemittances",
    defaultMessage: "Remittances due",
    description: "Filter",
  },
  filterNoSchedule: {
    id: "payroll.practice.filterNoSchedule",
    defaultMessage: "No pay schedule",
    description: "Filter",
  },
  filterChip: {
    id: "payroll.practice.filterChip",
    defaultMessage: "{label} {count}",
    description: "A filter chip with its count",
  },
  search: {
    id: "payroll.practice.search",
    defaultMessage: "Search organisation",
    description: "Search box label",
  },
  scope: {
    id: "payroll.practice.scope",
    defaultMessage: "Organisations",
    description: "Label of the my organisations / all practice switch",
  },
  scopeMine: {
    id: "payroll.practice.scopeMine",
    defaultMessage: "My organisations",
    description: "Scope option",
  },
  scopeAll: {
    id: "payroll.practice.scopeAll",
    defaultMessage: "All practice",
    description: "Scope option",
  },
  tableLabel: {
    id: "payroll.practice.tableLabel",
    defaultMessage: "Organisations and their next pay",
    description: "Accessible name of the table",
  },
  colOrganisation: {
    id: "payroll.practice.colOrganisation",
    defaultMessage: "Organisation",
    description: "Column",
  },
  colSchedule: {
    id: "payroll.practice.colSchedule",
    defaultMessage: "Pay schedule",
    description: "Column",
  },
  colPayDate: {
    id: "payroll.practice.colPayDate",
    defaultMessage: "Next pay date",
    description: "Column",
  },
  colRun: { id: "payroll.practice.colRun", defaultMessage: "Run", description: "Column" },
  colStatus: { id: "payroll.practice.colStatus", defaultMessage: "Status", description: "Column" },
  colRemittance: {
    id: "payroll.practice.colRemittance",
    defaultMessage: "Remittance due",
    description: "Column",
  },
  colAction: { id: "payroll.practice.colAction", defaultMessage: "Action", description: "Column" },
  daysLate: {
    id: "payroll.practice.daysLate",
    defaultMessage: "{days, plural, one {# day late} other {# days late}}",
    description: "Under a past pay date",
  },
  daysToGo: {
    id: "payroll.practice.daysToGo",
    defaultMessage: "{days, plural, =0 {today} one {in # day} other {in # days}}",
    description: "Under a coming pay date",
  },
  runNumber: {
    id: "payroll.practice.runNumber",
    defaultMessage:
      "{number} · {status, select, draft {Draft} calculated {Calculated} submitted {Submitted} approved {Approved} other {{status}}}",
    description: "The run of the due period and its status",
  },
  notStarted: {
    id: "payroll.practice.notStarted",
    defaultMessage: "Not started",
    description: "No run yet for the due period",
  },
  statusOverdue: {
    id: "payroll.practice.statusOverdue",
    defaultMessage: "Overdue",
    description: "Status chip",
  },
  statusAwaiting: {
    id: "payroll.practice.statusAwaiting",
    defaultMessage: "Awaiting approval",
    description: "Status chip: the run waits for the organisation's approver",
  },
  statusDue: {
    id: "payroll.practice.statusDue",
    defaultMessage: "{days, plural, =0 {Due today} one {Due in # day} other {Due in # days}}",
    description: "Status chip",
  },
  statusUpcoming: {
    id: "payroll.practice.statusUpcoming",
    defaultMessage: "Upcoming",
    description: "Status chip",
  },
  statusNoSchedule: {
    id: "payroll.practice.statusNoSchedule",
    defaultMessage: "No pay schedule",
    description: "Status chip",
  },
  remittance: {
    id: "payroll.practice.remittance",
    defaultMessage: "{date} · {amount}",
    description: "Remittance due date and amount",
  },
  remittanceOverdue: {
    id: "payroll.practice.remittanceOverdue",
    defaultMessage: "Overdue since {date} · {amount}",
    description: "A remittance past its due date",
  },
  offCycle: {
    id: "payroll.practice.offCycle",
    defaultMessage: "{count, plural, one {# off-cycle run open} other {# off-cycle runs open}}",
    description: "Under the organisation name",
  },
  actionRun: {
    id: "payroll.practice.actionRun",
    defaultMessage: "Run payroll",
    description: "Opens the organisation's pay-run wizard with the due period pre-selected",
  },
  actionContinue: {
    id: "payroll.practice.actionContinue",
    defaultMessage: "Continue run {number}",
    description: "Opens the run in progress",
  },
  actionOpen: {
    id: "payroll.practice.actionOpen",
    defaultMessage: "Open run {number}",
    description: "Opens the run (submitted or approved)",
  },
  actionSetUp: {
    id: "payroll.practice.actionSetUp",
    defaultMessage: "Set up a pay schedule",
    description: "Opens the organisation's payroll settings",
  },
  actionLabel: {
    id: "payroll.practice.actionLabel",
    defaultMessage: "{action}: {organisation}",
    description: "Accessible name of a row's action",
  },
  count: {
    id: "payroll.practice.count",
    defaultMessage:
      "{count, plural, one {# organisation} other {# organisations}} · most urgent first",
    description: "Under the table",
  },
  emptyTitle: {
    id: "payroll.practice.emptyTitle",
    defaultMessage: "No organisation to run payroll for yet",
    description: "Empty state heading",
  },
  emptyBody: {
    id: "payroll.practice.emptyBody",
    defaultMessage:
      "Organisations appear here when your practice assigns them to you (directly or through a group) and they use Numo9 Payroll. Ask your practice admin to assign you.",
    description: "Empty state text",
  },
  emptyDirectory: {
    id: "payroll.practice.emptyDirectory",
    defaultMessage: "Open directory",
    description: "Empty state action",
  },
  noMatch: {
    id: "payroll.practice.noMatch",
    defaultMessage: "No organisation matches this filter.",
    description: "Filtered list is empty",
  },
});
