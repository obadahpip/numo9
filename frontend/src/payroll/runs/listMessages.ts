import { defineMessages } from "@/i18n";

/** Pay-runs list (N-02-T19). */
export const lsm = defineMessages({
  title: { id: "payroll.runs.title", defaultMessage: "Pay runs", description: "Page heading" },
  newRun: {
    id: "payroll.runs.newRun",
    defaultMessage: "New pay run",
    description: "Button: opens the wizard (Alt+P)",
  },
  shortcut: {
    id: "payroll.runs.shortcut",
    defaultMessage: "Alt+P",
    description: "Shortcut shown beside New pay run",
  },
  statuses: {
    id: "payroll.runs.statuses",
    defaultMessage: "Status",
    description: "Group label of the status chips",
  },
  statusChip: {
    id: "payroll.runs.statusChip",
    defaultMessage:
      "{status, select, draft {Draft} calculated {Calculated} submitted {Submitted} approved {Approved} posted {Posted} paid {Paid} voided {Voided} other {{status}}} ({count})",
    description: "A status filter chip with its count",
  },
  status: {
    id: "payroll.runs.status",
    defaultMessage:
      "{status, select, draft {Draft} calculated {Calculated} submitted {Submitted} approved {Approved} posted {Posted} paid {Paid} voided {Voided} other {{status}}}",
    description: "A run's status",
  },
  runType: { id: "payroll.runs.runType", defaultMessage: "Run type", description: "Filter" },
  anyType: {
    id: "payroll.runs.anyType",
    defaultMessage: "All run types",
    description: "Empty choice of the run type filter",
  },
  type: {
    id: "payroll.runs.type",
    defaultMessage:
      "{type, select, regular {Regular} bonus {Bonus} termination {Termination} correction {Correction} reversal {Reversal} other {{type}}}",
    description: "A run type",
  },
  schedule: { id: "payroll.runs.schedule", defaultMessage: "Pay schedule", description: "Filter" },
  anySchedule: {
    id: "payroll.runs.anySchedule",
    defaultMessage: "All schedules",
    description: "Empty choice of the schedule filter",
  },
  search: {
    id: "payroll.runs.search",
    defaultMessage: "Search by run number (2026-25)",
    description: "Search field (/ focuses it)",
  },
  clear: { id: "payroll.runs.clear", defaultMessage: "Clear filters", description: "Button" },
  caption: {
    id: "payroll.runs.caption",
    defaultMessage: "Pay runs, newest pay date first",
    description: "Table caption",
  },
  colNumber: { id: "payroll.runs.colNumber", defaultMessage: "Run", description: "Column" },
  colType: { id: "payroll.runs.colType", defaultMessage: "Type", description: "Column" },
  colSchedule: {
    id: "payroll.runs.colSchedule",
    defaultMessage: "Schedule",
    description: "Column",
  },
  colPeriod: { id: "payroll.runs.colPeriod", defaultMessage: "Period", description: "Column" },
  colPayDate: { id: "payroll.runs.colPayDate", defaultMessage: "Pay date", description: "Column" },
  colEmployees: {
    id: "payroll.runs.colEmployees",
    defaultMessage: "Employees",
    description: "Column",
  },
  colGross: { id: "payroll.runs.colGross", defaultMessage: "Gross", description: "Column" },
  colNet: { id: "payroll.runs.colNet", defaultMessage: "Net", description: "Column" },
  colStatus: { id: "payroll.runs.colStatus", defaultMessage: "Status", description: "Column" },
  openRun: {
    id: "payroll.runs.openRun",
    defaultMessage: "Pay run {number}",
    description: "Link to a run",
  },
  stale: {
    id: "payroll.runs.stale",
    defaultMessage: "Needs recalculation",
    description: "Marker of a stale run",
  },
  results: {
    id: "payroll.runs.results",
    defaultMessage: "{shown} of {total} pay runs",
    description: "Result count",
  },
  loading: {
    id: "payroll.runs.loading",
    defaultMessage: "Loading pay runs…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.runs.unavailable",
    defaultMessage: "Pay runs can't be shown right now.",
    description: "Error state",
  },
  retry: { id: "payroll.runs.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "payroll.runs.empty",
    defaultMessage:
      "No pay run yet. Set up a pay schedule in Payroll settings, then start your first run.",
    description: "Teaching empty state",
  },
  noResults: {
    id: "payroll.runs.noResults",
    defaultMessage: "No pay run matches these filters.",
    description: "No results",
  },
  viewNotSaved: {
    id: "payroll.runs.viewNotSaved",
    defaultMessage: "The view wasn't saved.",
    description: "Error",
  },
  settings: {
    id: "payroll.runs.settings",
    defaultMessage: "Payroll settings",
    description: "Link",
  },
});
