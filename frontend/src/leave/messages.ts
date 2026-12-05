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

/** The leave request modal (M-03-T12, wireframe m03-321). */
export const lrm = defineMessages({
  open: {
    id: "leave.request.open",
    defaultMessage: "Request leave",
    description: "Button opening the request modal (keyboard: N on the calendar)",
  },
  title: { id: "leave.request.title", defaultMessage: "Request leave", description: "Modal title" },
  close: { id: "leave.request.close", defaultMessage: "Close", description: "× button" },
  employee: { id: "leave.request.employee", defaultMessage: "Employee", description: "Label" },
  chooseEmployee: {
    id: "leave.request.chooseEmployee",
    defaultMessage: "Choose an employee",
    description: "Empty option of the employee list",
  },
  type: { id: "leave.request.type", defaultMessage: "Type", description: "Label: leave policy" },
  chooseType: {
    id: "leave.request.chooseType",
    defaultMessage: "Choose a type of leave",
    description: "Empty option of the type list",
  },
  policyOption: {
    id: "leave.request.policyOption",
    defaultMessage: "{icon} {name}",
    description: "A leave policy in the type list: its icon and name",
  },
  first: { id: "leave.request.first", defaultMessage: "First day", description: "Label" },
  last: { id: "leave.request.last", defaultMessage: "Last day", description: "Label" },
  partDay: { id: "leave.request.partDay", defaultMessage: "Part day", description: "Group label" },
  full: { id: "leave.request.full", defaultMessage: "Full days", description: "Part-day option" },
  afternoon: {
    id: "leave.request.afternoon",
    defaultMessage: "First day: afternoon",
    description: "Part-day option: the first day counts half",
  },
  morning: {
    id: "leave.request.morning",
    defaultMessage: "Last day: morning",
    description: "Part-day option: the last day counts half",
  },
  hoursOption: {
    id: "leave.request.hoursOption",
    defaultMessage: "Hours…",
    description: "Part-day option: part of a single day in hours",
  },
  hours: {
    id: "leave.request.hours",
    defaultMessage: "Hours away",
    description: "Label of the hours field (single day)",
  },
  counted: {
    id: "leave.request.counted",
    defaultMessage: "Working days counted: {days}",
    description: "Heading of the working-day arithmetic",
  },
  arithmetic: {
    id: "leave.request.arithmetic",
    defaultMessage:
      "{calendar, plural, one {# calendar day} other {# calendar days}} − {weekend, plural, one {# weekend day} other {# weekend days}} − {holidays, plural, =0 {no statutory holiday} one {# statutory holiday} other {# statutory holidays}}{list, select, none {} other { ({list})}} = {days} × {perDay} h = {hours} h",
    description: "How the working days of a request are counted",
  },
  holidayItem: {
    id: "leave.request.holidayItem",
    defaultMessage: "{name} {date}{observed, select, yes { (observed)} other {}}",
    description: "A statutory holiday not counted in the request",
  },
  yearSplit: {
    id: "leave.request.yearSplit",
    defaultMessage:
      "The request spans the year end: it is taken from each year's balance separately.",
    description: "Note under the arithmetic when the request crosses December 31",
  },
  preview: {
    id: "leave.request.preview",
    defaultMessage: "Balance preview — {policy}",
    description: "Heading of the balance cards",
  },
  available: {
    id: "leave.request.available",
    defaultMessage: "Available now",
    description: "Balance card (balance less other pending requests)",
  },
  thisRequest: {
    id: "leave.request.thisRequest",
    defaultMessage: "This request",
    description: "Balance card",
  },
  after: { id: "leave.request.after", defaultMessage: "After", description: "Balance card" },
  amount: {
    id: "leave.request.amount",
    defaultMessage:
      "{sign, select, minus {− } other {}}{days} {count, plural, one {day} other {days}}",
    description: "A balance card's amount",
  },
  noBalance: {
    id: "leave.request.noBalance",
    defaultMessage: "{type} has no balance: the days are recorded, nothing is taken off a balance.",
    description: "Preview for unpaid leave / statutory holidays",
  },
  check: {
    id: "leave.request.check",
    defaultMessage:
      "Review: this request is {over} {count, plural, one {day} other {days}} more than the balance.",
    description: "Amber warning title: over the balance but allowed by the policy",
  },
  checkDetail: {
    id: "leave.request.checkDetail",
    defaultMessage:
      "The policy allows a negative balance{limit, select, none {} other { down to −{limit} days}}, so you can still submit. The approver will see it.",
    description: "Amber warning text",
  },
  fix: {
    id: "leave.request.fix",
    defaultMessage:
      "Fix before continuing: this request is {over} {count, plural, one {day} other {days}} more than the balance.",
    description: "Red error title: the request can't be submitted",
  },
  fixBalance: {
    id: "leave.request.fixBalance",
    defaultMessage:
      "This policy allows no negative balance: shorten the request or choose Unpaid leave.",
    description: "Red error text (leave.request.balance)",
  },
  fixLimit: {
    id: "leave.request.fixLimit",
    defaultMessage: "The policy allows going at most {limit} days below zero: shorten the request.",
    description: "Red error text (leave.request.negative_limit)",
  },
  noDays: {
    id: "leave.request.noDays",
    defaultMessage: "These dates have no working day: choose days the employee works.",
    description: "Preview with 0 working days",
  },
  previewFailed: {
    id: "leave.request.previewFailed",
    defaultMessage: "The balance preview isn't available: {reason}",
    description: "Preview refused by the server",
  },
  checking: {
    id: "leave.request.checking",
    defaultMessage: "Working out the days…",
    description: "Preview loading",
  },
  note: {
    id: "leave.request.note",
    defaultMessage: "Note to the approver (optional)",
    description: "Label",
  },
  goesTo: {
    id: "leave.request.goesTo",
    defaultMessage:
      "{kind, select, manager {Goes to: {name} (manager) · HR if no manager} other {Goes to: HR (no manager with a Numo9 user)}}",
    description: "Approver line",
  },
  cancel: { id: "leave.request.cancel", defaultMessage: "Cancel", description: "Button" },
  submit: { id: "leave.request.submit", defaultMessage: "Submit", description: "Button" },
  submitting: {
    id: "leave.request.submitting",
    defaultMessage: "Submitting…",
    description: "Button while sending",
  },
  failed: {
    id: "leave.request.failed",
    defaultMessage: "The request wasn't submitted: {reason}",
    description: "Server refusal",
  },
  filed: {
    id: "leave.request.filed",
    defaultMessage:
      "Leave requested for {name}: {days} {count, plural, one {day} other {days}}, sent for approval.",
    description: "Confirmation after submitting",
  },
});
