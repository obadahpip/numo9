/**
 * Sample leave data for the leave tests and Playwright specs (M-03): Maple & Pine Supply Co., an
 * Ontario employer, December 2026 (the wireframes' month) — Christmas Day Fri Dec 25 and Boxing
 * Day Sat Dec 26 observed Mon Dec 28.
 */
import type {
  BalanceRow,
  CalendarAnswer,
  CalendarEntry,
  InboxAnswer,
  InboxRow,
  LeaveRequest,
  LedgerEntry,
  Policy,
  Preview,
  StatementAnswer,
} from "./api";

export { ORG } from "@/people/fixtures";

const id = (n: number) => `00000000-0000-4000-8000-${String(n).padStart(12, "0")}`;

export const MAYA = id(1);
export const OMAR = id(2);
export const LUCIE = id(3);
export const PRIYA = id(4);
export const SALES = { id: id(90), code: "SALES", name: "Sales" };
export const VACATION_ID = id(50);
export const SICK_ID = id(51);
export const UNPAID_ID = id(52);

export const vacationRef = {
  id: VACATION_ID,
  name: "Vacation (Ontario)",
  leave_type: "vacation" as const,
  has_balance: true,
  hours_per_day: "7.5",
};

export const policy = (over: Partial<Policy> = {}): Policy => ({
  ...vacationRef,
  accrual_method: "per_period_pct",
  jurisdiction: "ON",
  follows_rule: true,
  accrual_rate: null,
  annual_days: null,
  carry_over_cap_days: "5",
  carry_over_expiry_months: null,
  allow_negative: true,
  negative_limit_days: "5",
  keep_service_on_rehire: false,
  active: true,
  archived: false,
  ...over,
});

export const POLICIES: Policy[] = [
  policy(),
  policy({
    id: SICK_ID,
    name: "Sick days (Ontario)",
    leave_type: "sick",
    accrual_method: "annual_grant",
    allow_negative: false,
    negative_limit_days: null,
  }),
  policy({
    id: UNPAID_ID,
    name: "Unpaid leave",
    leave_type: "unpaid",
    has_balance: false,
    accrual_method: "none",
    jurisdiction: "",
    follows_rule: false,
    allow_negative: false,
    negative_limit_days: null,
  }),
];

export const entry = (over: Partial<CalendarEntry> = {}): CalendarEntry => ({
  id: id(100),
  worker: OMAR,
  worker_name: "Omar Haddad",
  policy: vacationRef,
  start_date: "2026-12-21",
  end_date: "2026-12-24",
  starts_afternoon: false,
  ends_morning: false,
  days: "4",
  status: "approved",
  ...over,
});

export const calendar = (over: Partial<CalendarAnswer> = {}): CalendarAnswer => ({
  from: "2026-11-30",
  to: "2027-01-03",
  workers: [
    { id: MAYA, name: "Maya Chen", province: "ON", department: SALES },
    { id: OMAR, name: "Omar Haddad", province: "ON", department: SALES },
    { id: LUCIE, name: "Lucie Tremblay", province: "ON", department: SALES },
    { id: PRIYA, name: "Priya Singh", province: "ON", department: SALES },
  ],
  entries: [
    entry(),
    entry({
      id: id(101),
      worker: MAYA,
      worker_name: "Maya Chen",
      start_date: "2026-12-21",
      end_date: "2027-01-01",
      days: "7",
      status: "submitted",
    }),
    entry({
      id: id(102),
      worker: LUCIE,
      worker_name: "Lucie Tremblay",
      policy: { ...vacationRef, id: UNPAID_ID, name: "Unpaid leave", leave_type: "unpaid" },
      start_date: "2026-12-21",
      end_date: "2026-12-24",
      days: "4",
      status: "submitted",
    }),
  ],
  holidays: [
    {
      jurisdiction: "ON",
      code: "christmas_day",
      name: "Christmas Day",
      name_fr: "Noël",
      date: "2026-12-25",
      observed_on: "2026-12-25",
    },
    {
      jurisdiction: "ON",
      code: "boxing_day",
      name: "Boxing Day",
      name_fr: "Lendemain de Noël",
      date: "2026-12-26",
      observed_on: "2026-12-28",
    },
  ],
  missing_calendars: [],
  ...over,
});

export const preview = (over: Partial<Preview> = {}): Preview => ({
  worker: { id: MAYA, name: "Maya Chen" },
  policy: { ...vacationRef, allow_negative: true, negative_limit_days: "5" },
  start_date: "2026-12-21",
  end_date: "2027-01-01",
  calendar_days: 12,
  weekend_days: 2,
  holidays: [
    {
      date: "2026-12-25",
      name: "Christmas Day",
      name_fr: "Noël",
      observed: false,
      jurisdiction: "ON",
    },
    {
      date: "2026-12-28",
      name: "Boxing Day",
      name_fr: "Lendemain de Noël",
      observed: true,
      jurisdiction: "ON",
    },
    {
      date: "2027-01-01",
      name: "New Year's Day",
      name_fr: "Jour de l'An",
      observed: false,
      jurisdiction: "ON",
    },
  ],
  working_dates: [
    "2026-12-21",
    "2026-12-22",
    "2026-12-23",
    "2026-12-24",
    "2026-12-29",
    "2026-12-30",
    "2026-12-31",
  ],
  requested: "7",
  requested_hours: "52.5",
  balance: "5",
  pending: "0",
  available: "5",
  after: "-2",
  verdict: "check",
  code: "",
  approver: { kind: "manager", name: "Omar Haddad" },
  ...over,
});

export const request = (over: Partial<LeaveRequest> = {}): LeaveRequest => ({
  id: id(200),
  worker: { id: MAYA, name: "Maya Chen", province: "ON" },
  policy: vacationRef,
  start_date: "2026-12-21",
  end_date: "2027-01-01",
  starts_afternoon: false,
  ends_morning: false,
  hours: null,
  days: "7",
  hours_total: "52.5",
  note: "",
  status: "submitted",
  submitted_at: "2026-12-03T14:00:00Z",
  submitted_by: "Maya Chen",
  decided_at: null,
  decided_by: null,
  decision_reason: "",
  routed_to: "manager",
  approver: "Omar Haddad",
  allowed_actions: ["approved", "cancelled", "rejected"],
  created_at: "2026-12-03T14:00:00Z",
  can_decide: true,
  ...over,
});

const NAMES = [
  "Omar Haddad",
  "Lucie Tremblay",
  "Maya Chen",
  "Priya Singh",
  "Jacob Martin",
  "Aisha Rahman",
  "Leo Dubois",
  "Sara Lopez",
  "Noah Kim",
  "Emma Roy",
];

/** `count` pending requests of different employees (the inbox acceptance: 10). */
export function inboxRows(count = 10): InboxRow[] {
  return Array.from({ length: count }, (_, n) => ({
    ...request({
      id: id(300 + n),
      worker: { id: id(400 + n), name: NAMES[n % NAMES.length]!, province: "ON" },
      start_date: `2026-12-${String(7 + n).padStart(2, "0")}`,
      end_date: `2026-12-${String(7 + n).padStart(2, "0")}`,
      days: "1",
      hours_total: "7.5",
      submitted_at: `2026-12-0${(n % 9) + 1}T14:00:00Z`,
    }),
    flags: {
      department: SALES,
      overlap: n === 1 ? ["Maya Chen", "Omar Haddad"] : [],
      after: n === 2 ? "-2" : String(5 - (n % 3)),
      negative: n === 2 ? { after: "-2", verdict: "check" as const, code: "", limit: "5" } : null,
      holidays:
        n === 7
          ? [
              {
                date: "2027-02-15",
                name: "Family Day",
                name_fr: "Jour de la famille",
                observed: false,
                jurisdiction: "ON",
              },
            ]
          : [],
    },
  }));
}

export const inbox = (over: Partial<InboxAnswer> = {}): InboxAnswer => {
  const results = over.results ?? inboxRows();
  return {
    tab: "waiting",
    is_hr: true,
    counts: { waiting: results.length, all: results.length + 4, decided: 0 },
    results,
    ...over,
  };
};

export const balance = (over: Partial<BalanceRow> = {}): BalanceRow => ({
  worker: { id: MAYA, name: "Maya Chen" },
  policy: vacationRef,
  days: "5",
  hours: "37.5",
  amount: null,
  pending: "0",
  available: "5",
  entries: 5,
  entitlement: {
    years_of_service: 4,
    pct: "4",
    per_hour: null,
    annual_days: null,
    weeks: "2",
    rule: { jurisdiction: "ON", source: "ESA 2000, s. 33–35.2", client_confirmed: false },
    next_step: { on: "2027-03-12", years: 5, pct: "6", weeks: "3", days: null },
  },
  ...over,
});

export const ledgerEntry = (over: Partial<LedgerEntry> = {}): LedgerEntry => ({
  id: id(500),
  kind: "accrual",
  effective_date: "2026-06-26",
  days: "5",
  hours: "37.5",
  amount: null,
  reason: "",
  source: "accrual:2026-06-13:2026-06-26",
  expires_on: null,
  request: null,
  created_by: null,
  created_at: "2026-06-26T12:00:00Z",
  balance_days: "8",
  balance_hours: "60",
  ...over,
});

export const statement = (over: Partial<StatementAnswer> = {}): StatementAnswer => ({
  worker: { id: MAYA, name: "Maya Chen" },
  policy: vacationRef,
  year: 2026,
  brought_forward: { days: "0", hours: "0" },
  results: [
    ledgerEntry({
      id: id(501),
      kind: "carry_over",
      effective_date: "2026-01-01",
      days: "3",
      hours: "22.5",
      source: "carry_over:2025",
      balance_days: "3",
      balance_hours: "22.5",
    }),
    ledgerEntry(),
    ledgerEntry({
      id: id(502),
      kind: "taken",
      effective_date: "2026-07-13",
      days: "-3",
      hours: "-22.5",
      source: `request:${id(200)}:taken:2026`,
      request: id(200),
      created_by: "Omar Haddad",
      balance_days: "5",
      balance_hours: "37.5",
    }),
  ],
  ...over,
});
