import { defineMessages } from "@/i18n";

/** Console → Support: queue and SLA dashboard (T-05H-T09). */
export const m = defineMessages({
  crumb: {
    id: "console.support.crumb",
    defaultMessage: "Platform console · Support",
    description: "Breadcrumb of the console's Support page",
  },
  title: {
    id: "console.support.title",
    defaultMessage: "Support",
    description: "Heading of Console › Support",
  },
  intro: {
    id: "console.support.intro",
    defaultMessage:
      "Hypercare and warranty tickets mirrored from GitHub, with their SLA clocks in Eastern-time business days (Ontario holidays). Updated {time}.",
    description: "Under the heading; time = when the queue was read",
  },
  dashboardHeading: {
    id: "console.support.dashboardHeading",
    defaultMessage: "SLA dashboard (last 30 days)",
    description: "Section heading of the KPI tiles",
  },
  kpiOpen: { id: "console.support.kpi.open", defaultMessage: "Open tickets", description: "KPI" },
  kpiBreached: {
    id: "console.support.kpi.breached",
    defaultMessage: "SLA breached",
    description: "KPI: open tickets with a breached clock",
  },
  kpiAtRisk: {
    id: "console.support.kpi.atRisk",
    defaultMessage: "At risk",
    description: "KPI: open tickets with 25 % or less of their time left",
  },
  kpiAckOnTime: {
    id: "console.support.kpi.ackOnTime",
    defaultMessage: "Acknowledged on time",
    description: "KPI: share of tickets acknowledged by their deadline",
  },
  kpiAckMedian: {
    id: "console.support.kpi.ackMedian",
    defaultMessage: "Median time to acknowledge",
    description: "KPI: median business hours from report to acknowledgement",
  },
  kpiResolveOnTime: {
    id: "console.support.kpi.resolveOnTime",
    defaultMessage: "Resolved on time",
    description: "KPI: share of resolve clocks met",
  },
  kpiOf: {
    id: "console.support.kpi.of",
    defaultMessage: "{done} of {total}",
    description: "Under a compliance KPI: tickets on time of those due",
  },
  hours: {
    id: "console.support.hours",
    defaultMessage: "{hours, number} business h",
    description: "A duration in business hours",
  },
  noData: {
    id: "console.support.noData",
    defaultMessage: "No data yet",
    description: "KPI value when nothing was due",
  },
  openBySeverity: {
    id: "console.support.openBySeverity",
    defaultMessage: "Open by severity",
    description: "Heading of the open-by-severity counts",
  },
  severity: {
    id: "console.support.severity",
    defaultMessage: "Sev-{level}",
    description: "Severity level 1–4 (1 = critical)",
  },
  severityCount: {
    id: "console.support.severityCount",
    defaultMessage: "Sev-{level}: {count}",
    description: "Open tickets of one severity level",
  },
  queueHeading: {
    id: "console.support.queueHeading",
    defaultMessage: "Queue",
    description: "Section heading of the ticket table",
  },
  filterSeverity: {
    id: "console.support.filter.severity",
    defaultMessage: "Severity",
    description: "Filter label",
  },
  filterState: {
    id: "console.support.filter.state",
    defaultMessage: "SLA",
    description: "Filter label: SLA state",
  },
  filterAll: {
    id: "console.support.filter.all",
    defaultMessage: "All",
    description: "Filter option: no filter",
  },
  filterOpen: {
    id: "console.support.filter.open",
    defaultMessage: "Open tickets only",
    description: "Checkbox: hide closed tickets",
  },
  search: {
    id: "console.support.search",
    defaultMessage: "Search number or title",
    description: "Search box label",
  },
  keys: {
    id: "console.support.keys",
    defaultMessage: "Keys: J / K move between tickets, A acknowledges the selected one.",
    description: "Keyboard help under the queue",
  },
  colNumber: { id: "console.support.col.number", defaultMessage: "#", description: "Column" },
  colTitle: { id: "console.support.col.title", defaultMessage: "Ticket", description: "Column" },
  colSeverity: {
    id: "console.support.col.severity",
    defaultMessage: "Severity",
    description: "Column",
  },
  colOrg: {
    id: "console.support.col.org",
    defaultMessage: "Organisation",
    description: "Column",
  },
  colStatus: { id: "console.support.col.status", defaultMessage: "Status", description: "Column" },
  colAckBy: {
    id: "console.support.col.ackBy",
    defaultMessage: "Acknowledge by (ET)",
    description: "Column: acknowledgement deadline",
  },
  colResolveBy: {
    id: "console.support.col.resolveBy",
    defaultMessage: "Resolve by (ET)",
    description: "Column: resolution deadline",
  },
  colSla: { id: "console.support.col.sla", defaultMessage: "SLA", description: "Column" },
  colAction: {
    id: "console.support.col.action",
    defaultMessage: "Action",
    description: "Column",
  },
  none: { id: "console.support.none", defaultMessage: "—", description: "Empty cell" },
  acknowledge: {
    id: "console.support.acknowledge",
    defaultMessage: "Acknowledge #{number}",
    description: "Button: acknowledge a ticket",
  },
  acknowledged: {
    id: "console.support.acknowledgedNotice",
    defaultMessage: "Ticket #{number} acknowledged.",
    description: "Announcement after acknowledging",
  },
  onGithub: {
    id: "console.support.onGithub",
    defaultMessage: "GitHub #{number}",
    description: "Link to the GitHub issue",
  },
  notOnGithub: {
    id: "console.support.notOnGithub",
    defaultMessage: "Not on GitHub yet",
    description: "The request is waiting to be sent to GitHub",
  },
  screenshot: {
    id: "console.support.screenshot",
    defaultMessage: "Screenshot",
    description: "Link to the ticket's screenshot",
  },
  empty: {
    id: "console.support.empty",
    defaultMessage: "No ticket matches these filters.",
    description: "Empty queue",
  },
  loading: {
    id: "console.support.loading",
    defaultMessage: "Loading the support queue…",
    description: "While loading",
  },
  loadFailed: {
    id: "console.support.loadFailed",
    defaultMessage: "The support queue couldn't be loaded.",
    description: "Load error",
  },
  retry: { id: "console.support.retry", defaultMessage: "Try again", description: "Retry" },
  holidaysUnchecked: {
    id: "console.support.holidaysUnchecked",
    defaultMessage: "Holidays not checked",
    description: "The year has no Ontario holiday calendar yet; deadlines count weekends only",
  },
  state_on_track: {
    id: "console.support.state.onTrack",
    defaultMessage: "On track",
    description: "SLA state",
  },
  state_at_risk: {
    id: "console.support.state.atRisk",
    defaultMessage: "At risk",
    description: "SLA state: 25 % or less of the time left",
  },
  state_breached: {
    id: "console.support.state.breached",
    defaultMessage: "Breached",
    description: "SLA state: deadline missed",
  },
  state_met: { id: "console.support.state.met", defaultMessage: "Met", description: "SLA state" },
  status_received: {
    id: "console.support.status.received",
    defaultMessage: "Received",
    description: "Ticket status",
  },
  status_acknowledged: {
    id: "console.support.status.acknowledged",
    defaultMessage: "Acknowledged",
    description: "Ticket status",
  },
  status_in_progress: {
    id: "console.support.status.inProgress",
    defaultMessage: "In progress",
    description: "Ticket status",
  },
  status_fix_released: {
    id: "console.support.status.fixReleased",
    defaultMessage: "Fix released",
    description: "Ticket status",
  },
  status_closed: {
    id: "console.support.status.closed",
    defaultMessage: "Closed",
    description: "Ticket status",
  },
  integrityHeading: {
    id: "console.support.integrity.heading",
    defaultMessage: "Nightly integrity",
    description: "Section heading: results of the nightly integrity check suite (T-05H-T13)",
  },
  integrityNever: {
    id: "console.support.integrity.never",
    defaultMessage: "The integrity verifications haven't run yet.",
    description: "No integrity run stored",
  },
  integrityOk: {
    id: "console.support.integrity.ok",
    defaultMessage:
      "All verifications passed for {count, plural, one {# organisation} other {# organisations}} (run of {time}).",
    description: "Every integrity check passed",
  },
  integrityFailing: {
    id: "console.support.integrity.failing",
    defaultMessage:
      "{count, plural, one {# verification fails} other {# verifications fail}} (run of {time}). Treat each as Sev-1.",
    description: "Some integrity checks failed",
  },
  integrityCheck: {
    id: "console.support.integrity.check",
    defaultMessage: "Verification",
    description: "Column",
  },
  integrityResult: {
    id: "console.support.integrity.result",
    defaultMessage: "Result",
    description: "Column",
  },
  integrityDifference: {
    id: "console.support.integrity.difference",
    defaultMessage: "Difference",
    description: "Column: amount the invariant is off by",
  },
  integrity_failed: {
    id: "console.support.integrity.statusFailed",
    defaultMessage: "Failed",
    description: "Integrity result",
  },
  integrity_error: {
    id: "console.support.integrity.statusError",
    defaultMessage: "Couldn't run",
    description: "Integrity result: the check itself raised an error",
  },
  check_trial_balance: {
    id: "console.support.integrity.trialBalance",
    defaultMessage: "Trial balance = 0 (each book)",
    description: "Integrity check name",
  },
  check_ar_ap_subledger: {
    id: "console.support.integrity.subledger",
    defaultMessage: "AR/AP control = sub-ledger",
    description: "Integrity check name",
  },
  check_ar_open_revisions: {
    id: "console.support.integrity.openRevisions",
    defaultMessage: "AR = open current invoice revisions",
    description: "Integrity check name",
  },
  check_inventory_valuation: {
    id: "console.support.integrity.inventory",
    defaultMessage: "Inventory GL = valuation",
    description: "Integrity check name",
  },
  check_loan_schedule: {
    id: "console.support.integrity.loans",
    defaultMessage: "Loan liability = schedule",
    description: "Integrity check name",
  },
  check_stripe_clearing: {
    id: "console.support.integrity.stripe",
    defaultMessage: "Stripe clearing = Stripe balance",
    description: "Integrity check name",
  },
  check_tax_payment_status: {
    id: "console.support.integrity.taxPayments",
    defaultMessage: "Tax-payment status = provider",
    description: "Integrity check name",
  },
});
