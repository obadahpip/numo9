/** Pay schedule answers for the tests (same shapes as the N-02-T13 API). */
import type { PayPeriod, PaySchedule } from "./scheduleApi";

export const SCHEDULE_ID = "7a1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d";

export function period(overrides: Partial<PayPeriod> = {}): PayPeriod {
  return {
    start: "2026-11-22",
    end: "2026-12-05",
    nominal_pay_date: "2026-12-11",
    pay_date: "2026-12-11",
    moved_because: "",
    holiday: "",
    calendar_missing: false,
    number: 25,
    pay_dates_in_year: 26,
    periods_per_year: 26,
    adjusted: false,
    extra: false,
    days: 14,
    ...overrides,
  };
}

/** The next six bi-weekly pay dates from Dec 1, 2026 (Christmas moved to Thursday Dec 24). */
export const UPCOMING: PayPeriod[] = [
  period(),
  period({
    start: "2026-12-06",
    end: "2026-12-19",
    nominal_pay_date: "2026-12-25",
    pay_date: "2026-12-24",
    moved_because: "holiday",
    holiday: "Christmas Day",
    adjusted: true,
    number: 26,
  }),
  period({
    start: "2026-12-20",
    end: "2027-01-02",
    nominal_pay_date: "2027-01-08",
    pay_date: "2027-01-08",
    number: 1,
  }),
  period({
    start: "2027-01-03",
    end: "2027-01-16",
    nominal_pay_date: "2027-01-22",
    pay_date: "2027-01-22",
    number: 2,
  }),
  period({
    start: "2027-01-17",
    end: "2027-01-30",
    nominal_pay_date: "2027-02-05",
    pay_date: "2027-02-05",
    number: 3,
  }),
  period({
    start: "2027-01-31",
    end: "2027-02-13",
    nominal_pay_date: "2027-02-19",
    pay_date: "2027-02-19",
    number: 4,
  }),
];

export function schedule(overrides: Partial<PaySchedule> = {}): PaySchedule {
  return {
    id: SCHEDULE_ID,
    name: "Bi-weekly staff",
    frequency: "biweekly",
    frequency_label: "Bi-weekly",
    periods_per_year: 26,
    anchor_date: "2026-01-04",
    pay_date_offset_days: 6,
    holiday_rule: "previous",
    holiday_jurisdiction: "ON",
    jurisdiction_used: "ON",
    active: true,
    archived: false,
    employees: 12,
    has_runs: true,
    upcoming: UPCOMING,
    extra_period_years: [],
    ...overrides,
  };
}
