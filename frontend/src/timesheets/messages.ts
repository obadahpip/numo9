import { defineMessages } from "@/i18n";

/** Timesheet week grid (J-02-T08). */
export const tm = defineMessages({
  title: {
    id: "timesheets.week.title",
    defaultMessage: "Timesheet",
    description: "Page title of the weekly timesheet",
  },
  titleFor: {
    id: "timesheets.week.titleFor",
    defaultMessage: "Timesheet — {name}",
    description: "Page title with the person whose timesheet it is",
  },
  weekNav: {
    id: "timesheets.week.nav",
    defaultMessage: "Week",
    description: "Accessible name of the week navigation",
  },
  previous: {
    id: "timesheets.week.previous",
    defaultMessage: "Previous week",
    description: "Button: show the week before",
  },
  next: {
    id: "timesheets.week.next",
    defaultMessage: "Next week",
    description: "Button: show the week after",
  },
  thisWeek: {
    id: "timesheets.week.thisWeek",
    defaultMessage: "This week",
    description: "Button: back to the current week",
  },
  range: {
    id: "timesheets.week.range",
    defaultMessage: "{from} – {to}",
    description: "The week shown, e.g. Nov 23 – Nov 29, 2026",
  },
  person: {
    id: "timesheets.week.person",
    defaultMessage: "Person",
    description: "Picker of whose timesheet is shown (people who manage time)",
  },
  projectTask: {
    id: "timesheets.week.projectTask",
    defaultMessage: "Project · task",
    description: "Column header: the row's project and task",
  },
  billable: {
    id: "timesheets.week.billable",
    defaultMessage: "Billable",
    description: "Column header / checkbox: the time is billed to the customer",
  },
  yes: { id: "timesheets.week.yes", defaultMessage: "Yes", description: "Billable: yes" },
  no: { id: "timesheets.week.no", defaultMessage: "No", description: "Billable: no" },
  total: { id: "timesheets.week.total", defaultMessage: "Total", description: "Column header" },
  dayTotal: {
    id: "timesheets.week.dayTotal",
    defaultMessage: "Day total",
    description: "Row header of the totals per day",
  },
  noTask: {
    id: "timesheets.week.noTask",
    defaultMessage: "No task",
    description: "A row without a task",
  },
  cell: {
    id: "timesheets.week.cell",
    defaultMessage: "{row}, {day}",
    description: "Accessible name of a grid cell: the row and the day",
  },
  cellHelp: {
    id: "timesheets.week.cellHelp",
    defaultMessage:
      "Type a time like 1:30 or 1.5. Tab moves across the days, Enter moves down, Esc restores the cell.",
    description: "Help text under the grid",
  },
  badDuration: {
    id: "timesheets.week.badDuration",
    defaultMessage: "Enter a time like 1:30 or 1.5 (hours), or 90m.",
    description: "Cell error: the text isn't a duration",
  },
  saving: { id: "timesheets.week.saving", defaultMessage: "Saving…", description: "Cell state" },
  statusSummary: {
    id: "timesheets.week.statusSummary",
    defaultMessage: "{status} {hours} h",
    description: "Chip: hours of the week in a status, e.g. Draft 27:00 h",
  },
  submitWeek: {
    id: "timesheets.week.submit",
    defaultMessage: "Submit week ({hours} h)",
    description: "Button: send the week's draft and rejected time for approval",
  },
  submitted: {
    id: "timesheets.week.submitted",
    defaultMessage: "{hours} h sent for approval.",
    description: "Notice after submitting the week",
  },
  nothingToSubmit: {
    id: "timesheets.week.nothingToSubmit",
    defaultMessage: "Nothing to submit: this week has no draft or rejected time.",
    description: "Notice when Submit week finds nothing",
  },
  rejectedBy: {
    id: "timesheets.week.rejectedBy",
    defaultMessage: "Rejected by {name}: “{reason}” Edit the time to send it again.",
    description: "A rejected row: who rejected it and why",
  },
  addRow: {
    id: "timesheets.week.addRow",
    defaultMessage: "Add a row",
    description: "Button: add a project and task row to the grid",
  },
  addRowHelp: {
    id: "timesheets.week.addRowHelp",
    defaultMessage:
      "Pick a project, then its task. Completed and archived projects aren't offered.",
    description: "Help next to Add a row",
  },
  projectLabel: {
    id: "timesheets.field.projectLabel",
    defaultMessage: "{code} · {name}",
    description: "A project in a row or picker: its code and name",
  },
  project: { id: "timesheets.field.project", defaultMessage: "Project", description: "Field" },
  task: { id: "timesheets.field.task", defaultMessage: "Task", description: "Field" },
  chooseProject: {
    id: "timesheets.field.chooseProject",
    defaultMessage: "Choose a project",
    description: "Empty option of the project picker",
  },
  add: { id: "timesheets.week.add", defaultMessage: "Add", description: "Button: add the row" },
  cancel: { id: "timesheets.week.cancel", defaultMessage: "Cancel", description: "Button" },
  empty: {
    id: "timesheets.week.empty",
    defaultMessage: "No time this week",
    description: "Empty state title",
  },
  emptyBody: {
    id: "timesheets.week.emptyBody",
    defaultMessage:
      "Add a row for a project and type the hours in the days, or start the timer in the top bar.",
    description: "Empty state body",
  },
  failed: {
    id: "timesheets.week.failed",
    defaultMessage: "The timesheet couldn't be loaded",
    description: "Error state title",
  },
  retry: { id: "timesheets.retry", defaultMessage: "Try again", description: "Retry button" },
  approvals: {
    id: "timesheets.week.approvals",
    defaultMessage: "Time approvals",
    description: "Link to the approval inbox",
  },
  running: {
    id: "timesheets.week.running",
    defaultMessage: "A timer is running on {project}: its time joins the grid when it stops.",
    description: "Notice above the grid while a timer runs",
  },
});

/** Status words (chips and badges). */
export const statusMessages = defineMessages({
  draft: { id: "timesheets.status.draft", defaultMessage: "Draft", description: "Status" },
  submitted: {
    id: "timesheets.status.submitted",
    defaultMessage: "Submitted",
    description: "Status",
  },
  approved: {
    id: "timesheets.status.approved",
    defaultMessage: "Approved",
    description: "Status",
  },
  rejected: {
    id: "timesheets.status.rejected",
    defaultMessage: "Rejected",
    description: "Status",
  },
  billed: { id: "timesheets.status.billed", defaultMessage: "Billed", description: "Status" },
});

/** Timer chip in the top bar (J-02-T09). */
export const timerMessages = defineMessages({
  start: {
    id: "timesheets.timer.start",
    defaultMessage: "Start timer",
    description: "Top-bar chip when no timer runs: opens the start dialog",
  },
  startTitle: {
    id: "timesheets.timer.startTitle",
    defaultMessage: "Start a timer",
    description: "Title of the start dialog",
  },
  startButton: {
    id: "timesheets.timer.startButton",
    defaultMessage: "Start",
    description: "Button: start the timer",
  },
  running: {
    id: "timesheets.timer.running",
    defaultMessage: "Timer on {project}: {elapsed}",
    description: "Accessible name of the running timer chip, e.g. Timer on RENO-24: 1:24:10",
  },
  stop: { id: "timesheets.timer.stop", defaultMessage: "Stop", description: "Button: stop" },
  stopTimer: {
    id: "timesheets.timer.stopTimer",
    defaultMessage: "Stop timer",
    description: "Button of the overnight dialog",
  },
  discard: {
    id: "timesheets.timer.discard",
    defaultMessage: "Discard",
    description: "Button: drop the running timer without keeping its time",
  },
  notes: { id: "timesheets.timer.notes", defaultMessage: "Notes", description: "Field" },
  close: { id: "timesheets.timer.close", defaultMessage: "Close", description: "Dialog ×" },
  stopped: {
    id: "timesheets.timer.stopped",
    defaultMessage: "{hours} h kept on {project}.",
    description: "Announcement after stopping the timer",
  },
  overnightTitle: {
    id: "timesheets.timer.overnightTitle",
    defaultMessage: "This timer has run {hours} h",
    description: "Overnight dialog title",
  },
  overnightBody: {
    id: "timesheets.timer.overnightBody",
    defaultMessage: "It ran past midnight or for 10 hours or more. How should the time be kept?",
    description: "Overnight dialog explanation",
  },
  split: {
    id: "timesheets.timer.split",
    defaultMessage: "Split at midnight ({days})",
    description:
      "Overnight choice: one entry per day, e.g. Split at midnight (Nov 23 5:55, Nov 24 5:25)",
  },
  adjust: {
    id: "timesheets.timer.adjust",
    defaultMessage: "Adjust the time",
    description: "Overnight choice: type the real duration",
  },
  adjustField: {
    id: "timesheets.timer.adjustField",
    defaultMessage: "Time to keep",
    description: "Field of the Adjust choice",
  },
  keep: {
    id: "timesheets.timer.keep",
    defaultMessage: "Keep {hours} h on the start day",
    description: "Overnight choice: keep everything on one day (refused past 24 h a day)",
  },
  choice: {
    id: "timesheets.timer.choice",
    defaultMessage: "How to keep the time",
    description: "Accessible name of the overnight choices",
  },
});
