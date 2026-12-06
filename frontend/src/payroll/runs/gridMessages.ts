import { defineMessages } from "@/i18n";

/** Pay-run wizard step 2 — the hours & earnings grid (N-02-T16, wireframe n02-441). */
export const gm = defineMessages({
  title: {
    id: "payroll.grid.title",
    defaultMessage: "Hours & earnings",
    description: "Heading of step 2",
  },
  caption: {
    id: "payroll.grid.caption",
    defaultMessage: "Hours and earnings of {count, plural, one {# employee} other {# employees}}",
    description: "Accessible name of the grid",
  },
  loading: {
    id: "payroll.grid.loading",
    defaultMessage: "Loading hours and earnings…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.grid.unavailable",
    defaultMessage: "Hours and earnings can't be shown right now. Try again in a moment.",
    description: "Error state",
  },
  empty: {
    id: "payroll.grid.empty",
    defaultMessage:
      "Nobody is in this run yet. Employees with pay on the schedule are added when the run is calculated.",
    description: "Empty grid",
  },
  colEmployee: {
    id: "payroll.grid.colEmployee",
    defaultMessage: "Employee",
    description: "Column",
  },
  colProvince: { id: "payroll.grid.colProvince", defaultMessage: "Prov.", description: "Column" },
  colBasis: { id: "payroll.grid.colBasis", defaultMessage: "Pay basis", description: "Column" },
  colRate: { id: "payroll.grid.colRate", defaultMessage: "Rate", description: "Column" },
  colDays: { id: "payroll.grid.colDays", defaultMessage: "Days paid", description: "Column" },
  colHours: { id: "payroll.grid.colHours", defaultMessage: "Hours", description: "Column" },
  colRegular: {
    id: "payroll.grid.colRegular",
    defaultMessage: "Regular pay",
    description: "Column",
  },
  colOneOff: { id: "payroll.grid.colOneOff", defaultMessage: "One-off", description: "Column" },
  colGross: { id: "payroll.grid.colGross", defaultMessage: "Gross", description: "Column" },
  colDeductions: {
    id: "payroll.grid.colDeductions",
    defaultMessage: "Deductions",
    description: "Column",
  },
  colNet: { id: "payroll.grid.colNet", defaultMessage: "Net", description: "Column" },
  basis: {
    id: "payroll.grid.basis",
    defaultMessage: "{basis, select, salary {Salary} hourly {Hourly} other {No regular pay}}",
    description: "Pay basis of a line",
  },
  rateSalary: {
    id: "payroll.grid.rateSalary",
    defaultMessage: "{amount} a year",
    description: "Annual salary in the rate column",
  },
  rateHourly: {
    id: "payroll.grid.rateHourly",
    defaultMessage: "{amount} an hour",
    description: "Hourly rate in the rate column",
  },
  days: {
    id: "payroll.grid.days",
    defaultMessage: "{paid} of {total}",
    description: "Days paid of days in the period",
  },
  notHourly: {
    id: "payroll.grid.notHourly",
    defaultMessage: "Salaried: not paid by the hour",
    description: "Hours cell of a salaried employee",
  },
  changed: {
    id: "payroll.grid.changed",
    defaultMessage: "changed",
    description: "Marker of a changed cell (beside the dashed outline; never colour alone)",
  },
  hoursInput: {
    id: "payroll.grid.hoursInput",
    defaultMessage: "Hours for {name}",
    description: "Accessible name of the hours editor",
  },
  pending: {
    id: "payroll.grid.pending",
    defaultMessage: "{count, plural, one {# change not saved} other {# changes not saved}}",
    description: "Count of unsaved edits",
  },
  save: { id: "payroll.grid.save", defaultMessage: "Save changes", description: "Button" },
  undo: { id: "payroll.grid.undo", defaultMessage: "Undo (Ctrl+Z)", description: "Button" },
  saved: {
    id: "payroll.grid.saved",
    defaultMessage: "Changes saved.",
    description: "Announced after saving",
  },
  notSaved: {
    id: "payroll.grid.notSaved",
    defaultMessage: "The changes weren't saved.",
    description: "Generic refusal",
  },
  importTimesheets: {
    id: "payroll.grid.importTimesheets",
    defaultMessage: "Import approved timesheets",
    description: "Button: approved J-02 hours of the period",
  },
  importing: {
    id: "payroll.grid.importing",
    defaultMessage: "Importing…",
    description: "Button while importing",
  },
  imported: {
    id: "payroll.grid.imported",
    defaultMessage:
      "{imported, plural, =0 {No approved hours to import} one {Approved hours imported for # employee} other {Approved hours imported for # employees}}.",
    description: "Result of the timesheet import",
  },
  importedLine: {
    id: "payroll.grid.importedLine",
    defaultMessage:
      "{action, select, imported {{name}: {hours} approved hours} salaried {{name}: {hours} hours recorded (salaried, pay unchanged)} no_time {{name}: no approved time in the period} other {{name}: no timesheet person linked}}",
    description: "One employee's result of the timesheet import",
  },
  addItem: {
    id: "payroll.grid.addItem",
    defaultMessage: "Add one-off item",
    description: "Button: opens the one-off earning / deduction form",
  },
  itemEmployee: {
    id: "payroll.grid.itemEmployee",
    defaultMessage: "Employee",
    description: "Field",
  },
  itemKind: { id: "payroll.grid.itemKind", defaultMessage: "Kind", description: "Field" },
  itemKindOption: {
    id: "payroll.grid.itemKindOption",
    defaultMessage: "{kind, select, earning {Earning} other {Deduction}}",
    description: "Kind choice",
  },
  itemDescription: {
    id: "payroll.grid.itemDescription",
    defaultMessage: "Description",
    description: "Field",
  },
  itemAmount: { id: "payroll.grid.itemAmount", defaultMessage: "Amount", description: "Field" },
  itemAdd: { id: "payroll.grid.itemAdd", defaultMessage: "Add item", description: "Button" },
  itemCancel: { id: "payroll.grid.itemCancel", defaultMessage: "Cancel", description: "Button" },
  stale: {
    id: "payroll.grid.stale",
    defaultMessage:
      "This run changed after it was calculated. Recalculate before reviewing it (Ctrl+Enter).",
    description: "Inline stale banner (never a modal)",
  },
  recalculate: {
    id: "payroll.grid.recalculate",
    defaultMessage: "Recalculate",
    description: "Button",
  },
  calculating: {
    id: "payroll.grid.calculating",
    defaultMessage: "Calculating…",
    description: "Button while calculating",
  },
  proration: {
    id: "payroll.grid.proration",
    defaultMessage:
      "{name}: {perPeriod} for a full period × {paid} of {total} days employed = {amount}",
    description: "The pro-rating arithmetic in words under the grid",
  },
  prorationTitle: {
    id: "payroll.grid.prorationTitle",
    defaultMessage: "Pro-rated by calendar days employed in the period",
    description: "Heading of the pro-rating explanations",
  },
  totals: {
    id: "payroll.grid.totals",
    defaultMessage: "Totals",
    description: "Footer row",
  },
  keysButton: {
    id: "payroll.grid.keysButton",
    defaultMessage: "Keyboard shortcuts (?)",
    description: "Button: shows the grid's shortcuts",
  },
  keys: {
    id: "payroll.grid.keys",
    defaultMessage:
      "Arrows move between cells · Enter edits the hours, Enter again keeps them · Esc cancels · Ctrl+Z undoes the last change · Ctrl+Enter saves and recalculates · ? shows this list",
    description: "The grid's keyboard shortcuts",
  },
  back: { id: "payroll.grid.back", defaultMessage: "‹ Period", description: "Back to step 1" },
  next: {
    id: "payroll.grid.next",
    defaultMessage: "Calculate and review ›",
    description: "Next button of step 2",
  },
  readOnly: {
    id: "payroll.grid.readOnly",
    defaultMessage: "This run is {status}: its hours and earnings can't change here.",
    description: "When the run isn't editable",
  },
});
