import { defineMessages } from "@/i18n";

/** Pay-run wizard step 3, review (N-04-T26 breakdown + maxima badges, N-02-T17 review step). */
export const vm = defineMessages({
  loading: {
    id: "payroll.review.loading",
    defaultMessage: "Loading the calculation…",
    description: "While the review loads",
  },
  unavailable: {
    id: "payroll.review.unavailable",
    defaultMessage: "The calculation can't be shown right now. Try again in a moment.",
    description: "Error loading the review",
  },
  breakdownTitle: {
    id: "payroll.review.breakdownTitle",
    defaultMessage: "Per-employee breakdown",
    description: "Heading of the breakdown table",
  },
  breakdownLabel: {
    id: "payroll.review.breakdownLabel",
    defaultMessage:
      "Breakdown of {count, plural, one {# employee} other {# employees}}: gross, source deductions, net pay and employer cost",
    description: "Accessible name of the breakdown table",
  },
  colEmployee: {
    id: "payroll.review.colEmployee",
    defaultMessage: "Employee",
    description: "Column",
  },
  colProvince: {
    id: "payroll.review.colProvince",
    defaultMessage: "Prov.",
    description: "Column: province of employment",
  },
  colGross: { id: "payroll.review.colGross", defaultMessage: "Gross", description: "Column" },
  colPension: { id: "payroll.review.colPension", defaultMessage: "CPP/QPP", description: "Column" },
  colPremiums: {
    id: "payroll.review.colPremiums",
    defaultMessage: "EI/QPIP",
    description: "Column",
  },
  colTax: { id: "payroll.review.colTax", defaultMessage: "Income tax", description: "Column" },
  colOther: {
    id: "payroll.review.colOther",
    defaultMessage: "Other ded.",
    description: "Column: other deductions",
  },
  colNet: { id: "payroll.review.colNet", defaultMessage: "Net pay", description: "Column" },
  colEmployer: {
    id: "payroll.review.colEmployer",
    defaultMessage: "Employer cost",
    description: "Column",
  },
  totals: { id: "payroll.review.totals", defaultMessage: "Totals", description: "Totals row" },
  qppSuffix: {
    id: "payroll.review.qppSuffix",
    defaultMessage: "{amount} QPP",
    description: "A Quebec employee's pension amount, marked QPP",
  },
  includesSecond: {
    id: "payroll.review.includesSecond",
    defaultMessage: "incl. {plan} {amount}",
    description: "The second additional contribution included in the pension amount",
  },
  includesQpip: {
    id: "payroll.review.includesQpip",
    defaultMessage: "incl. QPIP {amount}",
    description: "QPIP included in the premiums amount",
  },
  notCalculated: {
    id: "payroll.review.notCalculated",
    defaultMessage: "Not calculated",
    description: "Badge: the line has no statutory calculation",
  },
  maximaTitle: {
    id: "payroll.review.maximaTitle",
    defaultMessage: "Maximums reached on this run",
    description: "Heading of the maxima sentences",
  },
  back: {
    id: "payroll.review.back",
    defaultMessage: "‹ Hours & earnings",
    description: "Back to step 2",
  },
  // N-02-T17 — the review step: stamp, stale, variance panel, rail details, submission
  stepTitle: {
    id: "payroll.review.stepTitle",
    defaultMessage: "Review the calculation",
    description: "Heading of step 3",
  },
  calculatedStamp: {
    id: "payroll.review.calculatedStamp",
    defaultMessage: "Calculated {when} · {editions}",
    description: "When the run was calculated and the payroll tables used",
  },
  missingTables: {
    id: "payroll.review.missingTables",
    defaultMessage:
      "No payroll tables were in force for {provinces} on the pay date, so those employees have no source deductions. Ask the platform owner to activate the edition, then recalculate.",
    description: "Provinces without an edition in force",
  },
  stale: {
    id: "payroll.review.stale",
    defaultMessage:
      "This run changed after it was calculated. Recalculate it before submitting it for approval.",
    description: "Inline stale banner of step 3",
  },
  recalculate: {
    id: "payroll.review.recalculate",
    defaultMessage: "Recalculate",
    description: "Button",
  },
  calculating: {
    id: "payroll.review.calculating",
    defaultMessage: "Calculating…",
    description: "While recalculating",
  },
  calculatingInBackground: {
    id: "payroll.review.calculatingInBackground",
    defaultMessage:
      "This run is large, so it's being calculated in the background. Reload this page in a minute to see the result.",
    description: "Recalculate answered 202 (background job)",
  },
  varianceTitle: {
    id: "payroll.review.varianceTitle",
    defaultMessage: "Variance vs last run ({number})",
    description: "Heading of the variance panel",
  },
  varianceTitleFirst: {
    id: "payroll.review.varianceTitleFirst",
    defaultMessage: "Variance",
    description: "Heading of the variance panel when there's no earlier run",
  },
  varianceRule: {
    id: "payroll.review.varianceRule",
    defaultMessage:
      "Flagged when net pay moves more than ±{threshold} %, or the employee is new or leaving.",
    description: "How employees are flagged",
  },
  noPrevious: {
    id: "payroll.review.noPrevious",
    defaultMessage:
      "There's no earlier approved run on this schedule to compare with, so only new and leaving employees are flagged.",
    description: "First run of a schedule, or an off-cycle run",
  },
  noneFlagged: {
    id: "payroll.review.noneFlagged",
    defaultMessage:
      "Nothing to flag: no employee's net pay moved more than ±{threshold} % since run {number}, and nobody is new or leaving.",
    description: "Variance panel with nothing flagged",
  },
  totalChange: {
    id: "payroll.review.totalChange",
    defaultMessage: "{label}: {from} → {to} ({change} %)",
    description: "A run total vs the last run",
  },
  totalChangeNoPercent: {
    id: "payroll.review.totalChangeNoPercent",
    defaultMessage: "{label}: {from} → {to}",
    description: "A run total vs the last run when the last one was zero",
  },
  flaggedList: {
    id: "payroll.review.flaggedList",
    defaultMessage: "{count, plural, one {# employee flagged} other {# employees flagged}}",
    description: "Accessible name of the flagged list",
  },
  flagNew: { id: "payroll.review.flagNew", defaultMessage: "New", description: "Variance flag" },
  flagLeaving: {
    id: "payroll.review.flagLeaving",
    defaultMessage: "Leaving",
    description: "Variance flag: final pay",
  },
  flagChange: {
    id: "payroll.review.flagChange",
    defaultMessage: "{change} %",
    description: "Variance flag: the net pay change in per cent",
  },
  flagNotOnRun: {
    id: "payroll.review.flagNotOnRun",
    defaultMessage: "Not on this run",
    description: "An employee of the last run missing from this one",
  },
  flagTerminated: {
    id: "payroll.review.flagTerminated",
    defaultMessage: "Terminated {date}",
    description: "An employee of the last run who was terminated",
  },
  netChange: {
    id: "payroll.review.netChange",
    defaultMessage: "Net {from} → {to}",
    description: "Net pay on the last run → this run",
  },
  railPension: {
    id: "payroll.review.railPension",
    defaultMessage: "· CPP/QPP",
    description: "Rail detail",
  },
  railPremiums: {
    id: "payroll.review.railPremiums",
    defaultMessage: "· EI/QPIP",
    description: "Rail detail",
  },
  railTax: {
    id: "payroll.review.railTax",
    defaultMessage: "· Income tax",
    description: "Rail detail",
  },
  railOther: {
    id: "payroll.review.railOther",
    defaultMessage: "· Other deductions",
    description: "Rail detail",
  },
  submit: {
    id: "payroll.review.submit",
    defaultMessage: "Submit for approval ›",
    description: "Button: moves the run to Submitted",
  },
  submitting: {
    id: "payroll.review.submitting",
    defaultMessage: "Submitting…",
    description: "While submitting",
  },
  submitHint: {
    id: "payroll.review.submitHint",
    defaultMessage: "Approvers are notified when the run is submitted.",
    description: "Under the submit button",
  },
  blockedStale: {
    id: "payroll.review.blockedStale",
    defaultMessage: "Recalculate first: the figures are out of date.",
    description: "Why submit is off",
  },
  blockedPermission: {
    id: "payroll.review.blockedPermission",
    defaultMessage: "You can review this run but not submit it.",
    description: "Why submit is off",
  },
  blockedStatus: {
    id: "payroll.review.blockedStatus",
    defaultMessage: "Only a calculated run can be submitted for approval.",
    description: "Why submit is off",
  },
  notSubmitted: {
    id: "payroll.review.notSubmitted",
    defaultMessage: "The run couldn't be submitted. Try again in a moment.",
    description: "Generic submit error",
  },
});
