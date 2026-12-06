import { defineMessages } from "@/i18n";

/** Statutory holiday calendar editor and the pay run's holiday panel (N-13-T11). */
export const hm = defineMessages({
  title: {
    id: "payroll.holidays.title",
    defaultMessage: "Statutory holidays",
    description: "Heading of the holiday calendar page and the settings link",
  },
  intro: {
    id: "payroll.holidays.intro",
    defaultMessage:
      "The days off with holiday pay per province or territory. Used by leave (working days), pay runs (statutory holiday pay) and remittance due dates.",
    description: "Intro under the heading",
  },
  jurisdiction: {
    id: "payroll.holidays.jurisdiction",
    defaultMessage: "Province or territory",
    description: "Label of the jurisdiction picker",
  },
  jurisdictionOption: {
    id: "payroll.holidays.jurisdictionOption",
    defaultMessage:
      "{code, select, AB {Alberta} BC {British Columbia} MB {Manitoba} NB {New Brunswick} NL {Newfoundland and Labrador} NS {Nova Scotia} NT {Northwest Territories} NU {Nunavut} ON {Ontario} PE {Prince Edward Island} QC {Quebec} SK {Saskatchewan} YT {Yukon} other {Federal (Canada Labour Code)}} ({code})",
    description: "A jurisdiction in the picker",
  },
  year: {
    id: "payroll.holidays.year",
    defaultMessage: "Year",
    description: "Label of the year tabs",
  },
  loading: {
    id: "payroll.holidays.loading",
    defaultMessage: "Loading the holiday calendar…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.holidays.unavailable",
    defaultMessage: "The holiday calendar can't be shown right now. Try again in a moment.",
    description: "Load error",
  },
  retry: {
    id: "payroll.holidays.retry",
    defaultMessage: "Try again",
    description: "Retry button",
  },
  missing: {
    id: "payroll.holidays.missing",
    defaultMessage:
      "No {year} calendar yet for this province or territory. Pay runs and leave can't count its holidays until the calendar is added — they never treat the year as having none.",
    description: "A year without a calendar",
  },
  seeded: {
    id: "payroll.holidays.seeded",
    defaultMessage: "Seeded from {source} · client to confirm",
    description: "Chip: calendar not yet confirmed by the client",
  },
  confirmed: {
    id: "payroll.holidays.confirmed",
    defaultMessage: "Confirmed by the client on {date}",
    description: "Chip: calendar confirmed",
  },
  add: {
    id: "payroll.holidays.add",
    defaultMessage: "Add organisation holiday",
    description: "Button opening the add form",
  },
  caption: {
    id: "payroll.holidays.caption",
    defaultMessage: "Holidays of {jurisdiction} in {year}",
    description: "Accessible caption of the holiday table",
  },
  colHoliday: {
    id: "payroll.holidays.colHoliday",
    defaultMessage: "Holiday",
    description: "Column",
  },
  colDate: {
    id: "payroll.holidays.colDate",
    defaultMessage: "Date",
    description: "Column",
  },
  colDayOff: {
    id: "payroll.holidays.colDayOff",
    defaultMessage: "Day off (observed)",
    description: "Column",
  },
  colOrigin: {
    id: "payroll.holidays.colOrigin",
    defaultMessage: "Applies",
    description: "Column: statutory or organisation holiday",
  },
  colActions: {
    id: "payroll.holidays.colActions",
    defaultMessage: "Actions",
    description: "Column",
  },
  statutory: {
    id: "payroll.holidays.statutory",
    defaultMessage: "⚖ Statutory",
    description: "Chip of a platform (statutory) holiday",
  },
  organisation: {
    id: "payroll.holidays.organisation",
    defaultMessage: "★ Organisation",
    description: "Chip of an organisation holiday",
  },
  moved: {
    id: "payroll.holidays.moved",
    defaultMessage: "Falls on a weekend → next working day",
    description: "Note on a moved day off",
  },
  hide: {
    id: "payroll.holidays.hide",
    defaultMessage: "Hide for us",
    description: "Hide a platform holiday for this organisation",
  },
  hideFor: {
    id: "payroll.holidays.hideFor",
    defaultMessage: "Hide {name} for this organisation",
    description: "Accessible name of the hide button",
  },
  edit: {
    id: "payroll.holidays.edit",
    defaultMessage: "Edit",
    description: "Edit an organisation holiday",
  },
  editFor: {
    id: "payroll.holidays.editFor",
    defaultMessage: "Edit {name}",
    description: "Accessible name of the edit button",
  },
  remove: {
    id: "payroll.holidays.remove",
    defaultMessage: "Remove",
    description: "Remove an organisation holiday",
  },
  removeFor: {
    id: "payroll.holidays.removeFor",
    defaultMessage: "Remove {name}",
    description: "Accessible name of the remove button",
  },
  hiddenTitle: {
    id: "payroll.holidays.hiddenTitle",
    defaultMessage: "Hidden for this organisation",
    description: "Heading of the hidden days list",
  },
  hiddenItem: {
    id: "payroll.holidays.hiddenItem",
    defaultMessage: "{name} · {date} — {reason}",
    description: "A hidden day",
  },
  showAgain: {
    id: "payroll.holidays.showAgain",
    defaultMessage: "Show again",
    description: "Remove the hide",
  },
  showAgainFor: {
    id: "payroll.holidays.showAgainFor",
    defaultMessage: "Show {name} again",
    description: "Accessible name of the show-again button",
  },
  formAdd: {
    id: "payroll.holidays.formAdd",
    defaultMessage: "Add organisation holiday",
    description: "Heading of the add form",
  },
  formEdit: {
    id: "payroll.holidays.formEdit",
    defaultMessage: "Edit {name}",
    description: "Heading of the edit form",
  },
  formHide: {
    id: "payroll.holidays.formHide",
    defaultMessage: "Hide {name} for this organisation",
    description: "Heading of the hide form",
  },
  name: {
    id: "payroll.holidays.name",
    defaultMessage: "Name",
    description: "Field",
  },
  nameFr: {
    id: "payroll.holidays.nameFr",
    defaultMessage: "Name in French (optional)",
    description: "Field",
  },
  date: {
    id: "payroll.holidays.date",
    defaultMessage: "Date",
    description: "Field",
  },
  dayOff: {
    id: "payroll.holidays.dayOff",
    defaultMessage: "Day off (empty: the same day)",
    description: "Field",
  },
  reason: {
    id: "payroll.holidays.reason",
    defaultMessage: "Reason (required, audited)",
    description: "Field",
  },
  reasonHint: {
    id: "payroll.holidays.reasonHint",
    defaultMessage:
      "Organisation holidays and hidden days change this organisation only and go to the audit log. Quebec: hide Good Friday and add Easter Monday when the employer chooses Easter Monday.",
    description: "Hint under the reason",
  },
  save: {
    id: "payroll.holidays.save",
    defaultMessage: "Save",
    description: "Save button",
  },
  saving: {
    id: "payroll.holidays.saving",
    defaultMessage: "Saving…",
    description: "Saving state",
  },
  cancel: {
    id: "payroll.holidays.cancel",
    defaultMessage: "Cancel",
    description: "Cancel button",
  },
  notSaved: {
    id: "payroll.holidays.notSaved",
    defaultMessage: "Not saved. Fix the fields marked below.",
    description: "Form error",
  },
  saved: {
    id: "payroll.holidays.saved",
    defaultMessage: "Saved. Leave and pay runs use the calendar from now on.",
    description: "Announcement after a change",
  },
  count: {
    id: "payroll.holidays.count",
    defaultMessage:
      "{statutory, plural, one {# statutory holiday} other {# statutory holidays}} + {own, plural, one {# organisation holiday} other {# organisation holidays}}",
    description: "Footer count",
  },
  readOnly: {
    id: "payroll.holidays.readOnly",
    defaultMessage: "You can see the calendar; someone who manages payroll settings changes it.",
    description: "Read-only note",
  },
  // ---- run panel ----
  panelTitle: {
    id: "payroll.holidays.panelTitle",
    defaultMessage: "Statutory holidays in this period",
    description: "Heading of the run panel",
  },
  panelSummary: {
    id: "payroll.holidays.panelSummary",
    defaultMessage:
      "{count, plural, one {# holiday} other {# holidays}} · {eligible, plural, =0 {nobody eligible} one {# eligible} other {# eligible}}",
    description: "Summary under the panel heading",
  },
  panelHoliday: {
    id: "payroll.holidays.panelHoliday",
    defaultMessage:
      "⚖ {name} · {date}{moved, select, true { → off {dayOff}} other {}} · {provinces}",
    description: "A holiday of the period",
  },
  panelCaption: {
    id: "payroll.holidays.panelCaption",
    defaultMessage: "Statutory holiday pay of each employee",
    description: "Accessible caption of the panel table",
  },
  colEmployee: {
    id: "payroll.holidays.colEmployee",
    defaultMessage: "Employee",
    description: "Column",
  },
  colProvince: {
    id: "payroll.holidays.colProvince",
    defaultMessage: "Prov.",
    description: "Column",
  },
  colEligible: {
    id: "payroll.holidays.colEligible",
    defaultMessage: "Eligible",
    description: "Column",
  },
  colFormula: {
    id: "payroll.holidays.colFormula",
    defaultMessage: "Formula (rule data)",
    description: "Column",
  },
  colHolidayPay: {
    id: "payroll.holidays.colHolidayPay",
    defaultMessage: "Holiday pay",
    description: "Column",
  },
  colWorked: {
    id: "payroll.holidays.colWorked",
    defaultMessage: "Worked (h)",
    description: "Column",
  },
  colPremium: {
    id: "payroll.holidays.colPremium",
    defaultMessage: "Premium",
    description: "Column",
  },
  status: {
    id: "payroll.holidays.status",
    defaultMessage:
      "{status, select, eligible {✓ Eligible} not_eligible {✕ Not eligible} pending {⏳ Waiting for the first day after} other {⚠ No rule}}",
    description: "Eligibility in words with an icon",
  },
  inSalary: {
    id: "payroll.holidays.inSalary",
    defaultMessage: "In salary ({amount})",
    description: "Holiday pay of a salaried employee, paid by the salary",
  },
  hoursFor: {
    id: "payroll.holidays.hoursFor",
    defaultMessage: "Hours {name} worked on {holiday}",
    description: "Accessible name of the hours field",
  },
  substituteFor: {
    id: "payroll.holidays.substituteFor",
    defaultMessage: "Substitute day instead of premium",
    description: "Checkbox label",
  },
  absentBefore: {
    id: "payroll.holidays.absentBefore",
    defaultMessage: "Absent without reason (dates)",
    description: "Label of the absent days field",
  },
  absentFor: {
    id: "payroll.holidays.absentFor",
    defaultMessage:
      "Days {name} was absent without reason around {holiday}, YYYY-MM-DD separated by commas",
    description: "Accessible name of the absent days field",
  },
  saveRow: {
    id: "payroll.holidays.saveRow",
    defaultMessage: "Save for {name}",
    description: "Save button of a row",
  },
  total: {
    id: "payroll.holidays.total",
    defaultMessage: "Total statutory holiday pay",
    description: "Footer row",
  },
  unconfirmed: {
    id: "payroll.holidays.unconfirmed",
    defaultMessage:
      "⚠ Review: the stat-pay rule of {provinces} is seeded and not yet confirmed by the client. You can still calculate.",
    description: "Amber check while a rule is unconfirmed",
  },
  noRule: {
    id: "payroll.holidays.noRule",
    defaultMessage:
      "⚠ No statutory holiday pay rule for {provinces} yet: enter the pay by hand if it is owed.",
    description: "Provinces without a rule",
  },
  missingCalendar: {
    id: "payroll.holidays.missingCalendar",
    defaultMessage:
      "⚠ No {year} holiday calendar for {jurisdiction} yet: its holidays aren't counted.",
    description: "A missing calendar in the run",
  },
  stale: {
    id: "payroll.holidays.stale",
    defaultMessage: "Changed: recalculate (Ctrl+Enter) to update the pay lines.",
    description: "After an attendance change",
  },
  openCalendar: {
    id: "payroll.holidays.openCalendar",
    defaultMessage: "Open holiday calendar",
    description: "Link to the calendar editor",
  },
  stubLines: {
    id: "payroll.holidays.stubLines",
    defaultMessage:
      "Holiday lines are added to each stub as “Statutory holiday pay” and “Holiday premium”.",
    description: "Note under the panel",
  },
});
