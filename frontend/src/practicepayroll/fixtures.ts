/** Practice payroll overview answers for the tests (N-10-T05 API shape; wireframe 510 data). */
import type { OrgPayrollRow, PayrollOverview } from "./api";

export const PRACTICE = "6ca1b880-64f7-4053-80e3-0c3618895553";
export const HARBOUR = "1b4c9d22-3a5e-4f61-9d70-2c8e1f0a7b31";
export const MAPLE = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const BIRCH = "0b1c2d3e-4f50-4617-8899-aabbccddeeff";
export const CEDAR = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d";
export const BIRCH_SCHEDULE = "3c2b1a09-8f7e-4d6c-9b5a-4e3d2c1b0a99";
export const HARBOUR_RUN = "9e8d7c6b-5a49-4382-9170-6f5e4d3c2b1a";
export const MAPLE_RUN = "2d3e4f50-6172-4839-a4b5-c6d7e8f90a1b";

const base = (id: string, name: string): OrgPayrollRow => ({
  organisation: { id, name },
  state: "no_schedule",
  payroll_due: false,
  awaiting_approval: false,
  remittance_due: false,
  next: null,
  schedules: [],
  remittance: null,
  open_off_cycle: 0,
});

export function rows(): OrgPayrollRow[] {
  const harbour: OrgPayrollRow = {
    ...base(HARBOUR, "Harbour Café Ltd."),
    state: "overdue",
    payroll_due: true,
    next: {
      schedule: { id: "a1", name: "Weekly", frequency: "weekly" },
      period_start: "2026-11-22",
      period_end: "2026-11-28",
      pay_date: "2026-12-04",
      days: -2,
      state: "overdue",
      run: { id: HARBOUR_RUN, number: "2026-49", status: "calculated" },
    },
  };
  const maple: OrgPayrollRow = {
    ...base(MAPLE, "Maple & Pine Supply Co."),
    state: "due",
    payroll_due: true,
    awaiting_approval: true,
    remittance_due: true,
    next: {
      schedule: { id: "a2", name: "Bi-weekly staff", frequency: "biweekly" },
      period_start: "2026-11-22",
      period_end: "2026-12-05",
      pay_date: "2026-12-11",
      days: 5,
      state: "due",
      run: { id: MAPLE_RUN, number: "2026-25", status: "submitted" },
    },
    remittance: {
      id: "r1",
      agency: "cra",
      period_start: "2026-11-01",
      period_end: "2026-11-30",
      due_date: "2026-12-15",
      days: 9,
      amount: "14212.30",
      overdue: false,
    },
  };
  const birch: OrgPayrollRow = {
    ...base(BIRCH, "Birch Holdings Inc."),
    state: "due",
    payroll_due: true,
    remittance_due: true,
    open_off_cycle: 1,
    next: {
      schedule: { id: BIRCH_SCHEDULE, name: "Semi-monthly", frequency: "semi_monthly" },
      period_start: "2026-12-01",
      period_end: "2026-12-15",
      pay_date: "2026-12-15",
      days: 9,
      state: "due",
      run: null,
    },
    remittance: {
      id: "r2",
      agency: "cra",
      period_start: "2026-11-01",
      period_end: "2026-11-30",
      due_date: "2026-12-15",
      days: 9,
      amount: "6480.95",
      overdue: false,
    },
  };
  const cedar = base(CEDAR, "Cedar Ridge Landscaping");
  for (const row of [harbour, maple, birch]) row.schedules = row.next ? [row.next] : [];
  return [harbour, maple, birch, cedar];
}

export function overview(overrides: Partial<PayrollOverview> = {}): PayrollOverview {
  return {
    practice: { id: PRACTICE, name: "Northfield CPA LLP" },
    today: "2026-12-06",
    due_days: 14,
    scope: "mine",
    scopes: ["mine"],
    filter: "all",
    counts: {
      all: 4,
      attention: 3,
      due: 3,
      overdue: 1,
      awaiting: 1,
      remittances: 2,
      no_schedule: 1,
    },
    results: rows(),
    ...overrides,
  };
}
