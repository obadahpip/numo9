import type { EntryPage, Options, TimeEntry, TimerState } from "./api";

/** Sample timesheet data for the J-02 screens' tests (week of Mon Nov 23, 2026). */
export const ORG = "0b9c6a2e-9a5e-4c55-8d1b-3c0f0d2f7a10";
export const MONDAY = "2026-11-23";
export const RENO = {
  id: "44444444-0000-4000-8000-000000000001",
  code: "RENO-24",
  name: "Kitchen renovation",
};
export const FIT = {
  id: "44444444-0000-4000-8000-000000000002",
  code: "FIT-07",
  name: "Store fit-out",
};
export const DEMO = { id: "55555555-0000-4000-8000-000000000001", name: "Demolition" };
export const VISIT = { id: "55555555-0000-4000-8000-000000000002", name: "Site visit" };
export const ALEX = { id: "66666666-0000-4000-8000-000000000001", name: "Alex Morin" };
export const JO = { id: "66666666-0000-4000-8000-000000000002", name: "Jo Tremblay" };
export const DANA = { id: "66666666-0000-4000-8000-000000000003", name: "Dana Lee" };

let next = 0;

export function timeEntry(over: Partial<TimeEntry> = {}): TimeEntry {
  next += 1;
  const minutes = over.minutes === undefined ? 60 : over.minutes;
  return {
    id: `77777777-0000-4000-8000-${String(next).padStart(12, "0")}`,
    user: ALEX,
    project: RENO,
    task: DEMO,
    date: MONDAY,
    minutes,
    duration:
      minutes === null
        ? "—"
        : `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`,
    billable: true,
    notes: "",
    rate: "95.00",
    cost_rate: "40.00",
    rate_source: "task",
    amount: "95.00",
    cost: "40.00",
    status: "draft",
    status_label: "Draft",
    running: false,
    timer_started_at: null,
    rejection_reason: "",
    submitted_at: null,
    decided_by: null,
    decided_at: null,
    can_edit: true,
    can_approve: false,
    blocked: "status",
    ...over,
  };
}

export function entryPage(results: TimeEntry[], over: Partial<EntryPage> = {}): EntryPage {
  const minutes = results.reduce((n, e) => n + (e.minutes ?? 0), 0);
  return {
    count: results.length,
    page: 1,
    pages: 1,
    page_size: 50,
    counts: { draft: 0, submitted: results.length, approved: 0, rejected: 0, billed: 0 },
    totals: { minutes, billable_minutes: minutes, amount: "0.00", cost: "0.00" },
    can_view_all: false,
    can_approve: false,
    can_manage: false,
    results,
    ...over,
  };
}

export const options: Options = {
  projects: [
    { ...RENO, status: "active", customer: "Birchwood Homes", tasks: [DEMO] },
    { ...FIT, status: "active", customer: null, tasks: [VISIT] },
  ],
  people: [],
  me: ALEX,
};

export function timerState(over: Partial<TimerState> = {}): TimerState {
  return {
    id: "88888888-0000-4000-8000-000000000001",
    started_at: "2026-11-23T14:00:00+00:00",
    elapsed_seconds: 5050,
    date: MONDAY,
    time_zone: "America/Toronto",
    project: RENO,
    task: DEMO,
    billable: true,
    notes: "",
    days: [{ date: MONDAY, minutes: 85 }],
    overnight: false,
    ...over,
  };
}
