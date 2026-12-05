import { defineMessages } from "@/i18n";

/** Shared leave labels (M-03): leave types with their icons, statuses, entries. */
export const lm = defineMessages({
  type: {
    id: "leave.type",
    defaultMessage:
      "{type, select, vacation {Vacation} sick {Sick leave} personal {Personal leave} bereavement {Bereavement leave} family_responsibility {Family responsibility leave} unpaid {Unpaid leave} statutory {Statutory holiday} other {{type}}}",
    description: "Leave type name (Canadian terms: vacation, never annual leave)",
  },
  status: {
    id: "leave.status",
    defaultMessage:
      "{status, select, draft {Draft} submitted {Pending} approved {Approved} rejected {Rejected} cancelled {Cancelled} other {{status}}}",
    description: "Leave request status (chip text, never colour alone)",
  },
  days: {
    id: "leave.days",
    defaultMessage: "{days} {count, plural, one {day} other {days}}",
    description: "A number of days of leave; days is the formatted number, count picks the plural",
  },
  hours: {
    id: "leave.hours",
    defaultMessage: "{hours} h",
    description: "A number of hours of leave",
  },
});

/** The leave calendar (M-03-T11, wireframe m03-320). */
export const lcm = defineMessages({
  title: { id: "leave.calendar.title", defaultMessage: "Leave", description: "Page heading" },
  loading: {
    id: "leave.calendar.loading",
    defaultMessage: "Loading the leave calendar…",
    description: "Loading state",
  },
  failed: {
    id: "leave.calendar.failed",
    defaultMessage: "The leave calendar couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "leave.calendar.retry", defaultMessage: "Try again", description: "Button" },
  views: {
    id: "leave.calendar.views",
    defaultMessage: "View",
    description: "Accessible name of the Month / Team toggle",
  },
  month: { id: "leave.calendar.month", defaultMessage: "Month", description: "View toggle" },
  team: { id: "leave.calendar.team", defaultMessage: "Team", description: "View toggle (T key)" },
  previous: {
    id: "leave.calendar.previous",
    defaultMessage: "{view, select, team {Previous week} other {Previous month}}",
    description: "Navigation button",
  },
  next: {
    id: "leave.calendar.next",
    defaultMessage: "{view, select, team {Next week} other {Next month}}",
    description: "Navigation button",
  },
  todayButton: { id: "leave.calendar.today", defaultMessage: "Today", description: "Button" },
  weekOf: {
    id: "leave.calendar.weekOf",
    defaultMessage: "Week of {date}",
    description: "Team view heading",
  },
  department: {
    id: "leave.calendar.department",
    defaultMessage: "Department",
    description: "Filter label",
  },
  allDepartments: {
    id: "leave.calendar.allDepartments",
    defaultMessage: "All",
    description: "Department filter: no filter",
  },
  province: {
    id: "leave.calendar.province",
    defaultMessage: "Province calendar",
    description: "Filter: whose statutory holidays shade the grid",
  },
  grid: {
    id: "leave.calendar.grid",
    defaultMessage: "Leave in {month}",
    description: "Accessible name of the month grid",
  },
  teamGrid: {
    id: "leave.calendar.teamGrid",
    defaultMessage: "Team leave, week of {date}",
    description: "Accessible name of the team grid",
  },
  employee: {
    id: "leave.calendar.employee",
    defaultMessage: "Employee",
    description: "Team grid column header",
  },
  dayLabel: {
    id: "leave.calendar.dayLabel",
    defaultMessage:
      "{date}{holiday, select, none {} other {, statutory holiday: {holiday}}}{weekend, select, yes {, weekend} other {}}, {count, plural, =0 {nobody away} one {# person away} other {# people away}}",
    description: "Accessible name of a day cell",
  },
  teamCell: {
    id: "leave.calendar.teamCell",
    defaultMessage: "{name}, {date}: {what}",
    description: "Accessible name of a team grid cell",
  },
  atWork: {
    id: "leave.calendar.atWork",
    defaultMessage: "no leave",
    description: "Team grid cell: the employee isn't away",
  },
  holiday: {
    id: "leave.calendar.holiday",
    defaultMessage: "Stat holiday",
    description: "Label on a statutory holiday cell, above its name",
  },
  entry: {
    id: "leave.calendar.entry",
    defaultMessage: "{name} · {type}{pending, select, yes { — pending} other {}}",
    description: "A leave bar on the calendar; pending ones say so in words",
  },
  more: {
    id: "leave.calendar.more",
    defaultMessage: "+{count} more",
    description: "More absences than fit in a day cell",
  },
  details: {
    id: "leave.calendar.details",
    defaultMessage: "{date}",
    description: "Heading of the selected day's panel",
  },
  pick: {
    id: "leave.calendar.pick",
    defaultMessage: "Who is away",
    description: "Heading of the day panel before a day is chosen (Enter or click on a day)",
  },
  federal: {
    id: "leave.calendar.federal",
    defaultMessage: "Federal (Canada Labour Code)",
    description: "Province calendar option for federally regulated employers",
  },
  nobody: {
    id: "leave.calendar.nobody",
    defaultMessage: "Nobody is away.",
    description: "Selected day without leave",
  },
  detailEntry: {
    id: "leave.calendar.detailEntry",
    defaultMessage:
      "{name} — {type}, {start} to {end} ({days}){pending, select, yes {, pending approval} other {}}",
    description: "One absence in the selected day's panel",
  },
  legend: { id: "leave.calendar.legend", defaultMessage: "Legend", description: "Heading" },
  legendPending: {
    id: "leave.calendar.legendPending",
    defaultMessage: "Pending approval (dashed border + the word “pending”)",
    description: "Legend entry",
  },
  legendOff: {
    id: "leave.calendar.legendOff",
    defaultMessage: "Weekend / statutory holiday (not counted)",
    description: "Legend entry",
  },
  overlaps: {
    id: "leave.calendar.overlaps",
    defaultMessage: "Overlaps",
    description: "Heading of the overlap warnings",
  },
  overlap: {
    id: "leave.calendar.overlap",
    defaultMessage: "{away} of {size} in {department} are away {from}–{to}.",
    description: "Team overlap warning",
  },
  overlapRule: {
    id: "leave.calendar.overlapRule",
    defaultMessage: "Flagged, not blocked.",
    description: "Under an overlap warning: overlapping leave is allowed",
  },
  noOverlaps: {
    id: "leave.calendar.noOverlaps",
    defaultMessage: "No team has half or more of its people away.",
    description: "Overlap panel without warnings",
  },
  missing: {
    id: "leave.calendar.missing",
    defaultMessage:
      "No statutory holiday calendar for {list} yet: those holidays aren't shaded. Ask the platform owner to add it.",
    description: "A year/jurisdiction without a holiday calendar",
  },
  keyboard: {
    id: "leave.calendar.keyboard",
    defaultMessage:
      "Keyboard: arrows move the focused day · Enter opens the day · Page Up / Page Down change the month · T = team view · ? = shortcuts",
    description: "Keyboard hint under the calendar",
  },
  shortcuts: {
    id: "leave.calendar.shortcuts",
    defaultMessage: "Keyboard shortcuts",
    description: "Heading of the shortcut list (? key)",
  },
  shortcutList: {
    id: "leave.calendar.shortcutList",
    defaultMessage:
      "← → previous / next day · ↑ ↓ previous / next week · Home / End start / end of the week · Page Up / Page Down previous / next month · Enter: who is away that day · T: month or team view",
    description: "Shortcut list",
  },
  empty: {
    id: "leave.calendar.empty",
    defaultMessage: "No employees to show. Add employees, then their leave appears here.",
    description: "Empty state",
  },
});
