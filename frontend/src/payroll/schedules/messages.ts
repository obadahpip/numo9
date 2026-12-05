import { defineMessages } from "@/i18n";

/** Pay schedules settings with the period preview (N-02-T14). */
export const sm = defineMessages({
  title: {
    id: "payroll.schedules.title",
    defaultMessage: "Pay schedules",
    description: "Heading of the pay schedules section of payroll settings",
  },
  intro: {
    id: "payroll.schedules.intro",
    defaultMessage:
      "How often each group of employees is paid. Periods and pay dates are worked out from the first day of a period; a pay date on a weekend or statutory holiday moves by the schedule's rule.",
    description: "Under the heading",
  },
  add: {
    id: "payroll.schedules.add",
    defaultMessage: "Add pay schedule",
    description: "Button: opens the form for a new schedule",
  },
  empty: {
    id: "payroll.schedules.empty",
    defaultMessage: "No pay schedule yet. Add one to start running payroll.",
    description: "Empty state",
  },
  loading: {
    id: "payroll.schedules.loading",
    defaultMessage: "Loading pay schedules…",
    description: "Loading state",
  },
  unavailable: {
    id: "payroll.schedules.unavailable",
    defaultMessage: "Pay schedules can't be shown right now. Try again in a moment.",
    description: "Error state",
  },
  colName: { id: "payroll.schedules.colName", defaultMessage: "Name", description: "Column" },
  colFrequency: {
    id: "payroll.schedules.colFrequency",
    defaultMessage: "Frequency",
    description: "Column",
  },
  colNext: {
    id: "payroll.schedules.colNext",
    defaultMessage: "Next pay date",
    description: "Column",
  },
  colEmployees: {
    id: "payroll.schedules.colEmployees",
    defaultMessage: "Employees",
    description: "Column",
  },
  frequencyCell: {
    id: "payroll.schedules.frequencyCell",
    defaultMessage: "{frequency} ({periods} a year)",
    description: "Frequency with the pay periods a year, e.g. Bi-weekly (26 a year)",
  },
  inactive: {
    id: "payroll.schedules.inactive",
    defaultMessage: "Inactive",
    description: "Chip on an inactive schedule",
  },
  edit: {
    id: "payroll.schedules.edit",
    defaultMessage: "Edit {name}",
    description: "Button: edit a schedule",
  },
  formNew: {
    id: "payroll.schedules.formNew",
    defaultMessage: "New pay schedule",
    description: "Heading of the form for a new schedule",
  },
  formEdit: {
    id: "payroll.schedules.formEdit",
    defaultMessage: "Edit {name}",
    description: "Heading of the form editing a schedule",
  },
  name: { id: "payroll.schedules.name", defaultMessage: "Name", description: "Field" },
  frequency: {
    id: "payroll.schedules.frequency",
    defaultMessage: "Frequency",
    description: "Field",
  },
  frequencyOption: {
    id: "payroll.schedules.frequencyOption",
    defaultMessage:
      "{frequency, select, weekly {Weekly (52 a year)} biweekly {Bi-weekly (26 a year)} semi_monthly {Semi-monthly (24 a year)} monthly {Monthly (12 a year)} other {{frequency}}}",
    description: "Frequency choice with its periods a year",
  },
  anchor: {
    id: "payroll.schedules.anchor",
    defaultMessage: "First day of a pay period",
    description: "Field",
  },
  anchorHint: {
    id: "payroll.schedules.anchorHint",
    defaultMessage:
      "Periods repeat from this day. Semi-monthly: the 1st or the 16th. Monthly: the 1st to the 28th.",
    description: "Help under the field",
  },
  offset: {
    id: "payroll.schedules.offset",
    defaultMessage: "Days from the end of the period to the pay date",
    description: "Field",
  },
  offsetHint: {
    id: "payroll.schedules.offsetHint",
    defaultMessage: "0 pays on the last day of the period; 6 pays the Friday after a Saturday.",
    description: "Help under the field",
  },
  holidayRule: {
    id: "payroll.schedules.holidayRule",
    defaultMessage: "Pay date on a weekend or statutory holiday",
    description: "Field",
  },
  holidayRuleOption: {
    id: "payroll.schedules.holidayRuleOption",
    defaultMessage:
      "{rule, select, previous {Move to the previous business day} next {Move to the next business day} none {Don't move it} other {{rule}}}",
    description: "Holiday rule choice",
  },
  jurisdiction: {
    id: "payroll.schedules.jurisdiction",
    defaultMessage: "Statutory holidays of",
    description: "Field",
  },
  jurisdictionDefault: {
    id: "payroll.schedules.jurisdictionDefault",
    defaultMessage: "The organisation's province",
    description: "Empty choice of the holidays field",
  },
  active: {
    id: "payroll.schedules.active",
    defaultMessage: "Active (new pay runs can use it)",
    description: "Checkbox",
  },
  save: { id: "payroll.schedules.save", defaultMessage: "Save schedule", description: "Button" },
  saving: { id: "payroll.schedules.saving", defaultMessage: "Saving…", description: "Button" },
  cancel: { id: "payroll.schedules.cancel", defaultMessage: "Cancel", description: "Button" },
  archive: {
    id: "payroll.schedules.archive",
    defaultMessage: "Archive schedule",
    description: "Button",
  },
  archiveConfirm: {
    id: "payroll.schedules.archiveConfirm",
    defaultMessage: "Archive {name}? Its pay runs keep it; new runs can't use it.",
    description: "Confirmation before archiving",
  },
  saved: {
    id: "payroll.schedules.saved",
    defaultMessage: "{name} saved.",
    description: "Announced after saving",
  },
  archived: {
    id: "payroll.schedules.archived",
    defaultMessage: "{name} archived.",
    description: "Announced after archiving",
  },
  notSaved: {
    id: "payroll.schedules.notSaved",
    defaultMessage: "The schedule wasn't saved. Review the fields marked below.",
    description: "Error after a refused save",
  },
  frozen: {
    id: "payroll.schedules.frozen",
    defaultMessage:
      "Pay runs already use this schedule: its frequency and first period day can't change.",
    description: "Hint when the period fields are locked",
  },
  previewTitle: {
    id: "payroll.schedules.previewTitle",
    defaultMessage: "Next 6 pay dates",
    description: "Heading of the preview list",
  },
  previewEmpty: {
    id: "payroll.schedules.previewEmpty",
    defaultMessage: "Fill in the frequency and the first day of a period to see the pay dates.",
    description: "Preview before the fields are filled",
  },
  previewItem: {
    id: "payroll.schedules.previewItem",
    defaultMessage: "{payDate} — period {start} to {end}",
    description: "One pay date in the preview with its period",
  },
  previewNumber: {
    id: "payroll.schedules.previewNumber",
    defaultMessage: "Pay date {number} of {total} in {year}",
    description: "The pay date's rank in its year",
  },
  movedHoliday: {
    id: "payroll.schedules.movedHoliday",
    defaultMessage: "Moved from {nominal} ({holiday})",
    description: "The pay date moved off a statutory holiday",
  },
  movedWeekend: {
    id: "payroll.schedules.movedWeekend",
    defaultMessage: "Moved from {nominal} (weekend)",
    description: "The pay date moved off a weekend",
  },
  extraPayDate: {
    id: "payroll.schedules.extraPayDate",
    defaultMessage: "Extra pay date — the year has {total}",
    description: "Flag on the 27th (53rd) pay date",
  },
  extraYears: {
    id: "payroll.schedules.extraYears",
    defaultMessage:
      "{years} {count, plural, one {has} other {have}} one pay date more than usual ({periods} + 1). Income tax is still annualised over {periods} pay periods (CRA T4127).",
    description: "Banner when a year has 27 bi-weekly (53 weekly) pay dates",
  },
  calendarMissing: {
    id: "payroll.schedules.calendarMissing",
    defaultMessage:
      "No statutory holiday calendar for {year} yet: only weekends were skipped for this pay date.",
    description: "A year without a holiday calendar (never read as no holidays)",
  },
  readOnly: {
    id: "payroll.schedules.readOnly",
    defaultMessage:
      "You can see pay schedules; changing them needs the Manage pay schedules permission.",
    description: "For people without payroll.schedules.manage",
  },
});
