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

/** The leave approval inbox (M-03-T13, wireframe m03-323). */
export const lim = defineMessages({
  title: {
    id: "leave.inbox.title",
    defaultMessage: "Leave approvals",
    description: "Page heading",
  },
  link: {
    id: "leave.inbox.link",
    defaultMessage: "Approvals",
    description: "Link from the leave calendar to the approval inbox",
  },
  calendarLink: {
    id: "leave.inbox.calendarLink",
    defaultMessage: "Leave calendar",
    description: "Link back to the calendar",
  },
  tabs: {
    id: "leave.inbox.tabs",
    defaultMessage: "Requests",
    description: "Accessible name of the tab list",
  },
  tab: {
    id: "leave.inbox.tab",
    defaultMessage:
      "{tab, select, waiting {Waiting for me} all {All pending} other {Decided}}{count, select, none {} other { ({count})}}",
    description: "Inbox tab with its count",
  },
  loading: {
    id: "leave.inbox.loading",
    defaultMessage: "Loading requests…",
    description: "Loading",
  },
  failed: {
    id: "leave.inbox.failed",
    defaultMessage: "The requests couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "leave.inbox.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "leave.inbox.empty",
    defaultMessage:
      "{tab, select, decided {You haven't decided any leave request yet.} other {Nothing waiting: every leave request has been decided.}}",
    description: "Empty state",
  },
  grid: {
    id: "leave.inbox.grid",
    defaultMessage: "Leave requests",
    description: "Accessible name of the table",
  },
  selectAll: {
    id: "leave.inbox.selectAll",
    defaultMessage: "Select every request",
    description: "Header checkbox",
  },
  selectRow: {
    id: "leave.inbox.selectRow",
    defaultMessage: "Select {name}, {dates}",
    description: "Row checkbox",
  },
  employee: { id: "leave.inbox.employee", defaultMessage: "Employee", description: "Column" },
  type: { id: "leave.inbox.type", defaultMessage: "Type", description: "Column" },
  dates: { id: "leave.inbox.dates", defaultMessage: "Dates", description: "Column" },
  workingDays: {
    id: "leave.inbox.workingDays",
    defaultMessage: "Working days",
    description: "Column",
  },
  balanceAfter: {
    id: "leave.inbox.balanceAfter",
    defaultMessage: "Balance after",
    description: "Column",
  },
  flags: { id: "leave.inbox.flags", defaultMessage: "Flags", description: "Column" },
  submitted: { id: "leave.inbox.submitted", defaultMessage: "Submitted", description: "Column" },
  decision: {
    id: "leave.inbox.decision",
    defaultMessage: "Decision",
    description: "Column (Decided tab)",
  },
  range: {
    id: "leave.inbox.range",
    defaultMessage: "{start}{same, select, yes {} other { – {end}}}",
    description: "Dates of a request",
  },
  noBalance: {
    id: "leave.inbox.noBalance",
    defaultMessage: "No balance",
    description: "Balance after for leave without a balance",
  },
  overlap: {
    id: "leave.inbox.overlap",
    defaultMessage:
      "Overlaps: {names} also away{department, select, none {} other { ({department})}}",
    description: "Flag: colleagues of the same department away on some of the days",
  },
  negative: {
    id: "leave.inbox.negative",
    defaultMessage: "Negative balance{limit, select, none {} other { (policy allows −{limit})}}",
    description: "Flag: the balance goes below zero, allowed by the policy",
  },
  beyond: {
    id: "leave.inbox.beyond",
    defaultMessage: "Over the balance: approving is refused until the balance allows it",
    description: "Flag: the balance doesn't cover the request (policy allows no negative balance)",
  },
  holidayFlag: {
    id: "leave.inbox.holidayFlag",
    defaultMessage: "{name} ({date}) not counted",
    description: "Flag: a statutory holiday inside the request is not counted",
  },
  decided: {
    id: "leave.inbox.decided",
    defaultMessage: "{status}{reason, select, none {} other { — {reason}}}",
    description: "Decided tab: the decision and its reason",
  },
  selected: {
    id: "leave.inbox.selected",
    defaultMessage: "{count, plural, one {# selected} other {# selected}}",
    description: "Bulk bar",
  },
  approve: {
    id: "leave.inbox.approve",
    defaultMessage: "Approve ({count})",
    description: "Bulk approve button (keyboard: A)",
  },
  reject: {
    id: "leave.inbox.reject",
    defaultMessage: "Reject…",
    description: "Opens the reject dialog (keyboard: R)",
  },
  rejectTitle: {
    id: "leave.inbox.rejectTitle",
    defaultMessage: "{count, plural, one {Reject # request} other {Reject # requests}}",
    description: "Reject dialog title",
  },
  rejectWho: {
    id: "leave.inbox.rejectWho",
    defaultMessage: "{names}{more, plural, =0 {} other { and # more}} (the selection)",
    description: "Reject dialog: whose requests",
  },
  reason: {
    id: "leave.inbox.reason",
    defaultMessage: "Reason (sent to each employee, required)",
    description: "Reject dialog field",
  },
  reasonRequired: {
    id: "leave.inbox.reasonRequired",
    defaultMessage: "Say why the requests are rejected: each employee reads it.",
    description: "Reject without a reason",
  },
  notified: {
    id: "leave.inbox.notified",
    defaultMessage: "The employees are notified (email and in the app) in their language.",
    description: "Reject dialog note",
  },
  cancel: { id: "leave.inbox.cancel", defaultMessage: "Cancel", description: "Button" },
  confirmReject: {
    id: "leave.inbox.confirmReject",
    defaultMessage: "Reject",
    description: "Reject dialog primary button",
  },
  close: { id: "leave.inbox.close", defaultMessage: "Close", description: "Dialog × button" },
  working: {
    id: "leave.inbox.working",
    defaultMessage: "Sending the decisions…",
    description: "Bulk decision in progress",
  },
  done: {
    id: "leave.inbox.done",
    defaultMessage:
      "{decision, select, approve {{count, plural, one {# request approved.} other {# requests approved.}}} other {{count, plural, one {# request rejected.} other {# requests rejected.}}}}",
    description: "Bulk decision result",
  },
  someFailed: {
    id: "leave.inbox.someFailed",
    defaultMessage:
      "{count, plural, one {# request wasn't decided:} other {# requests weren't decided:}}",
    description: "Heading of the refusals of a bulk decision",
  },
  failedItem: {
    id: "leave.inbox.failedItem",
    defaultMessage: "{name}: {detail}",
    description: "One refused request",
  },
  decideFailed: {
    id: "leave.inbox.decideFailed",
    defaultMessage: "The decisions weren't sent: {reason}",
    description: "Bulk decision refused as a whole",
  },
  ownNote: {
    id: "leave.inbox.ownNote",
    defaultMessage:
      "Your own requests aren't listed: nobody approves their own leave (they go to HR).",
    description: "Note under the table",
  },
  approveNote: {
    id: "leave.inbox.approveNote",
    defaultMessage:
      "Approving puts each request on the calendar and takes its days off the balance once.",
    description: "Note under the table",
  },
  keyboard: {
    id: "leave.inbox.keyboard",
    defaultMessage:
      "Keyboard: ↑ ↓ move between rows · Space selects a row · Shift+↓ extends the selection · A approves the selection · R rejects",
    description: "Keyboard hint",
  },
});

/** The Leave tab of the employee profile (M-03-T14, wireframe m03-322). */
export const lbm = defineMessages({
  loading: {
    id: "leave.balances.loading",
    defaultMessage: "Loading leave balances…",
    description: "Loading",
  },
  failed: {
    id: "leave.balances.failed",
    defaultMessage: "The leave balances couldn't be loaded.",
    description: "Error state",
  },
  retry: { id: "leave.balances.retry", defaultMessage: "Try again", description: "Button" },
  empty: {
    id: "leave.balances.empty",
    defaultMessage:
      "No leave policy applies to this employee yet. Set up leave policies, then their balances appear here.",
    description: "Empty state",
  },
  cards: {
    id: "leave.balances.cards",
    defaultMessage: "Leave balances",
    description: "Accessible name of the balance cards",
  },
  pending: {
    id: "leave.balances.pending",
    defaultMessage: "{days} pending approval · {available} available",
    description: "Under a balance: submitted requests and what remains",
  },
  method: {
    id: "leave.balances.method",
    defaultMessage:
      "{method, select, pct {{pct} % of earnings} hour {{rate} h per hour worked} grant {{days} days a year} other {No accrual}}{rule, select, none {} other { · {rule} rule}}",
    description: "How a balance accrues, and the employment-standards rule it follows",
  },
  next: {
    id: "leave.balances.next",
    defaultMessage: "Next: {what} from {date} ({years, plural, one {# year} other {# years}})",
    description: "The next change of entitlement by years of service",
  },
  nextWhat: {
    id: "leave.balances.nextWhat",
    defaultMessage:
      "{pct, select, none {} other {{pct} %}}{both, select, yes { and } other {}}{weeks, select, none {} other {{weeks} weeks}}{days, select, none {} other {{days} days a year}}",
    description: "What the next entitlement step gives",
  },
  noNext: { id: "leave.balances.noNext", defaultMessage: "Next: —", description: "No higher step" },
  unconfirmed: {
    id: "leave.balances.unconfirmed",
    defaultMessage: "Rule to be confirmed by the client",
    description: "The employment-standards rule hasn't been confirmed yet (phase plan §1.5)",
  },
  ledger: {
    id: "leave.balances.ledger",
    defaultMessage: "{policy} ledger (every change is an entry; balance = sum of entries)",
    description: "Ledger heading",
  },
  policy: {
    id: "leave.balances.policy",
    defaultMessage: "Leave",
    description: "Ledger policy select",
  },
  year: { id: "leave.balances.year", defaultMessage: "Year", description: "Ledger year select" },
  allYears: {
    id: "leave.balances.allYears",
    defaultMessage: "All years",
    description: "Year option",
  },
  date: { id: "leave.balances.date", defaultMessage: "Date", description: "Column" },
  entry: { id: "leave.balances.entry", defaultMessage: "Entry", description: "Column" },
  source: { id: "leave.balances.source", defaultMessage: "Source", description: "Column" },
  days: { id: "leave.balances.days", defaultMessage: "Days", description: "Column" },
  hours: { id: "leave.balances.hours", defaultMessage: "Hours", description: "Column" },
  balance: { id: "leave.balances.balance", defaultMessage: "Balance", description: "Column" },
  by: { id: "leave.balances.by", defaultMessage: "By", description: "Column" },
  audit: {
    id: "leave.balances.audit",
    defaultMessage: "Audit",
    description: "Column: history button",
  },
  kind: {
    id: "leave.balances.kind",
    defaultMessage:
      "{kind, select, accrual {Accrual} taken {Taken} adjustment {Adjustment} carry_over {Carry-over} expiry {Expiry} payout {Payout} other {{kind}}}",
    description: "Ledger entry kind",
  },
  broughtForward: {
    id: "leave.balances.broughtForward",
    defaultMessage: "Brought forward from {year}",
    description: "First ledger line of a year",
  },
  sourceAccrual: {
    id: "leave.balances.sourceAccrual",
    defaultMessage: "Pay period {from} – {to}",
    description: "Source of an accrual",
  },
  sourceGrant: {
    id: "leave.balances.sourceGrant",
    defaultMessage: "Yearly grant {year}",
    description: "Source of a yearly grant",
  },
  sourceRequest: {
    id: "leave.balances.sourceRequest",
    defaultMessage: "{cancel, select, yes {Cancelled leave request} other {Leave request}}",
    description: "Source of a taken entry or its reversal",
  },
  sourceCarry: {
    id: "leave.balances.sourceCarry",
    defaultMessage: "Year end {year}",
    description: "Source of a carry-over / expiry entry",
  },
  system: {
    id: "leave.balances.system",
    defaultMessage: "System",
    description: "Entry made by a job",
  },
  noEntries: {
    id: "leave.balances.noEntries",
    defaultMessage: "No entries for this period.",
    description: "Empty ledger",
  },
  adjust: {
    id: "leave.balances.adjust",
    defaultMessage: "Adjust balance…",
    description: "Opens the adjustment drawer (HR / payroll only)",
  },
  adjustTitle: {
    id: "leave.balances.adjustTitle",
    defaultMessage: "Adjust {policy} balance",
    description: "Drawer title",
  },
  unit: {
    id: "leave.balances.unit",
    defaultMessage: "In",
    description: "Days / hours toggle label",
  },
  inDays: { id: "leave.balances.inDays", defaultMessage: "Days", description: "Unit option" },
  inHours: { id: "leave.balances.inHours", defaultMessage: "Hours", description: "Unit option" },
  amount: {
    id: "leave.balances.amount",
    defaultMessage: "{unit, select, hours {Hours} other {Days}} (+ adds, − removes)",
    description: "Adjustment amount field",
  },
  effective: {
    id: "leave.balances.effective",
    defaultMessage: "Effective date",
    description: "Adjustment field",
  },
  reason: {
    id: "leave.balances.reason",
    defaultMessage: "Reason (required, in the audit log)",
    description: "Adjustment field",
  },
  reasonRequired: {
    id: "leave.balances.reasonRequired",
    defaultMessage: "Say why the balance is adjusted: the reason goes to the audit log.",
    description: "Adjustment without a reason",
  },
  amountRequired: {
    id: "leave.balances.amountRequired",
    defaultMessage: "Enter a number other than zero, e.g. 0.5 or -1.",
    description: "Adjustment amount missing or zero",
  },
  save: { id: "leave.balances.save", defaultMessage: "Save", description: "Button" },
  cancel: { id: "leave.balances.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "leave.balances.close", defaultMessage: "Close", description: "Drawer × button" },
  saved: {
    id: "leave.balances.saved",
    defaultMessage:
      "Adjustment saved: {days} {count, plural, one {day} other {days}}. It's in the ledger and the audit log; the balance is now {balance}.",
    description: "Confirmation",
  },
  saveFailed: {
    id: "leave.balances.saveFailed",
    defaultMessage: "The adjustment wasn't saved: {reason}",
    description: "Server refusal",
  },
  appendOnly: {
    id: "leave.balances.appendOnly",
    defaultMessage:
      "Append-only: an entry is never edited; a correction is a new adjustment. Rehire: service restarts unless the policy keeps it.",
    description: "Note under the ledger",
  },
  historyLabel: {
    id: "leave.balances.historyLabel",
    defaultMessage: "{kind} of {date}",
    description: "Title of an entry's audit history drawer",
  },
  perDay: {
    id: "leave.balances.perDay",
    defaultMessage: "Hours per day: {hours}",
    description: "Note: the conversion between days and hours",
  },
});
