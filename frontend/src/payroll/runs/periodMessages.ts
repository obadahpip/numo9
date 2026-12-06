import { defineMessages } from "@/i18n";

/** Pay-run wizard step 1 — period, pay date, run type and pre-flight checklist (N-02-T15). */
export const pfm = defineMessages({
  newTitle: {
    id: "payroll.period.newTitle",
    defaultMessage: "New pay run",
    description: "Heading of the new pay run screen",
  },
  runType: {
    id: "payroll.period.runType",
    defaultMessage: "Run type",
    description: "Group label of the run type choices",
  },
  runTypeOption: {
    id: "payroll.period.runTypeOption",
    defaultMessage:
      "{type, select, regular {Regular} bonus {Bonus} termination {Termination} correction {Correction} reversal {Reversal} other {{type}}}",
    description: "A run type",
  },
  offCycleHint: {
    id: "payroll.period.offCycleHint",
    defaultMessage:
      "Off-cycle runs (bonus, termination, correction) don't use up a regular period; bonus and termination lump sums use the bonus method.",
    description: "Under the run type choices",
  },
  schedule: {
    id: "payroll.period.schedule",
    defaultMessage: "Pay schedule",
    description: "Field",
  },
  scheduleOption: {
    id: "payroll.period.scheduleOption",
    defaultMessage: "{name} ({periods} a year)",
    description: "A schedule in the picker",
  },
  noSchedule: {
    id: "payroll.period.noSchedule",
    defaultMessage: "No pay schedule yet. Add one in Payroll settings first.",
    description: "When there's no schedule",
  },
  settingsLink: {
    id: "payroll.period.settingsLink",
    defaultMessage: "Open Payroll settings",
    description: "Link to the pay schedules",
  },
  period: { id: "payroll.period.period", defaultMessage: "Pay period", description: "Field" },
  periodOption: {
    id: "payroll.period.periodOption",
    defaultMessage: "{start} – {end} (period {number} of {total})",
    description: "A pay period in the picker",
  },
  payDate: { id: "payroll.period.payDate", defaultMessage: "Pay date", description: "Label" },
  payDateRule: {
    id: "payroll.period.payDateRule",
    defaultMessage:
      "Pay date = period end + {offset, plural, one {# day} other {# days}}. {rule, select, previous {A pay date on a weekend or statutory holiday moves to the previous business day (schedule rule).} next {A pay date on a weekend or statutory holiday moves to the next business day (schedule rule).} other {The pay date isn't moved for weekends or holidays (schedule rule).}}",
    description: "How the pay date is worked out",
  },
  tablesByPayDate: {
    id: "payroll.period.tablesByPayDate",
    defaultMessage: "Tax tables are chosen by the pay date ({payDate}).",
    description: "Under the pay date",
  },
  offCyclePayDate: {
    id: "payroll.period.offCyclePayDate",
    defaultMessage: "Pay date",
    description: "Field of an off-cycle run",
  },
  note: {
    id: "payroll.period.note",
    defaultMessage: "What this run is for",
    description: "Field (required for a correction)",
  },
  noteHint: {
    id: "payroll.period.noteHint",
    defaultMessage: "Required for a correction: which run and which amounts it corrects.",
    description: "Help under the note field",
  },
  create: {
    id: "payroll.period.create",
    defaultMessage: "Create draft run",
    description: "Button: creates the draft run and runs the checks",
  },
  creating: {
    id: "payroll.period.creating",
    defaultMessage: "Creating…",
    description: "Button while creating",
  },
  notCreated: {
    id: "payroll.period.notCreated",
    defaultMessage: "The run wasn't created.",
    description: "Generic refusal",
  },
  summary: {
    id: "payroll.period.summary",
    defaultMessage: "{schedule} · {period} · paid {payDate}",
    description: "The run's period on step 1",
  },
  summaryOffCycle: {
    id: "payroll.period.summaryOffCycle",
    defaultMessage: "{type} run · paid {payDate}",
    description: "An off-cycle run's period on step 1",
  },
  periodNumber: {
    id: "payroll.period.periodNumber",
    defaultMessage: "Period {number} of {total} in {year}",
    description: "The period's rank in the year",
  },
  extraPeriod: {
    id: "payroll.period.extraPeriod",
    defaultMessage:
      "This is pay date {number} of {total} in {year}: one more than usual. Income tax is still annualised over {periods} pay periods (CRA T4127).",
    description: "Flag on the 27th (53rd) pay date",
  },
  movedPayDate: {
    id: "payroll.period.movedPayDate",
    defaultMessage: "The schedule's pay date for this period is {date}.",
    description: "When the run's pay date differs from the schedule's",
  },
  checksTitle: {
    id: "payroll.period.checksTitle",
    defaultMessage: "Pre-flight checks",
    description: "Heading of the checklist",
  },
  checksIntro: {
    id: "payroll.period.checksIntro",
    defaultMessage:
      "Run before calculation. Fix the red items; amber items can stay but are worth a look.",
    description: "Under the heading",
  },
  checksLoading: {
    id: "payroll.period.checksLoading",
    defaultMessage: "Running the checks…",
    description: "While the checks load",
  },
  checksFailed: {
    id: "payroll.period.checksFailed",
    defaultMessage: "The checks couldn't run. Try again in a moment.",
    description: "Error",
  },
  rerun: {
    id: "payroll.period.rerun",
    defaultMessage: "Run the checks again",
    description: "Button",
  },
  checksAgain: {
    id: "payroll.period.checksAgain",
    defaultMessage:
      "The list is refreshed each time you come back to this step; each fix link opens the record and returns here.",
    description: "Under the checklist",
  },
  severity: {
    id: "payroll.period.severity",
    defaultMessage:
      "{severity, select, fix {Fix before continuing} check {Worth a look} passed {Passed} other {{severity}}}",
    description: "The severity of a check, in words (never colour alone)",
  },
  fixLink: {
    id: "payroll.period.fixLink",
    defaultMessage:
      "{code, select, td1_missing {Open Tax (TD1) tab} sin_missing {Open the employee} sin_invalid {Open the employee} tables_missing {Open Tables in use} contractor {Open in hours & earnings} terminated_with_hours {Open in hours & earnings} negative_net {Open in hours & earnings} gl_mapping {Open GL mapping} bank_missing {Open Bank tab} province_change {View province history} other {Fix it}}",
    description: "The fix link of a check, by rule",
  },
  fixLinkFor: {
    id: "payroll.period.fixLinkFor",
    defaultMessage: "{link}: {worker}",
    description: "Accessible name of a fix link naming the employee",
  },
  counts: {
    id: "payroll.period.counts",
    defaultMessage:
      "{blocking, plural, =0 {Nothing blocks the run} one {# item to fix} other {# items to fix}} · {warnings, plural, =0 {nothing to look at} one {# worth a look} other {# worth a look}}",
    description: "Summary of the checklist",
  },
  next: {
    id: "payroll.period.next",
    defaultMessage: "Hours & earnings ›",
    description: "Next button of step 1",
  },
  nextBlocked: {
    id: "payroll.period.nextBlocked",
    defaultMessage: "Fix {count, plural, one {# item} other {# items}} before continuing",
    description: "Why Next is disabled",
  },
  nextWaiting: {
    id: "payroll.period.nextWaiting",
    defaultMessage: "Wait for the checks to finish",
    description: "Why Next is disabled while the checks run",
  },
  discard: {
    id: "payroll.period.discard",
    defaultMessage: "Discard draft",
    description: "Button: discards the draft run",
  },
});
