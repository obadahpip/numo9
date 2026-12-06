/** Practice payroll overview (N-10-T05): `GET /api/v1/practice/payroll/overview`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type PayrollState = "overdue" | "due" | "upcoming" | "no_schedule";
export type OverviewFilter =
  "all" | "attention" | "due" | "overdue" | "awaiting" | "remittances" | "no_schedule";
export type OverviewScope = "mine" | "all";

export const FILTERS: OverviewFilter[] = [
  "all",
  "attention",
  "due",
  "overdue",
  "awaiting",
  "remittances",
  "no_schedule",
];

export interface ScheduleNext {
  schedule: { id: string; name: string; frequency: string };
  period_start: string;
  period_end: string;
  pay_date: string;
  /** Days from today to the pay date (negative once past). */
  days: number;
  state: Exclude<PayrollState, "no_schedule">;
  run: { id: string; number: string; status: string } | null;
}

export interface RemittanceDue {
  id: string;
  agency: string;
  period_start: string;
  period_end: string;
  due_date: string;
  days: number;
  amount: string;
  overdue: boolean;
}

export interface OrgPayrollRow {
  organisation: { id: string; name: string };
  state: PayrollState;
  payroll_due: boolean;
  awaiting_approval: boolean;
  remittance_due: boolean;
  next: ScheduleNext | null;
  schedules: ScheduleNext[];
  remittance: RemittanceDue | null;
  open_off_cycle: number;
}

export interface PayrollOverview {
  practice: { id: string; name: string };
  today: string;
  due_days: number;
  scope: OverviewScope;
  scopes: OverviewScope[];
  filter: OverviewFilter;
  counts: Record<OverviewFilter, number>;
  results: OrgPayrollRow[];
}

export const OVERVIEW_URL = "/api/v1/practice/payroll/overview";

export function isFilter(value: string | undefined | null): value is OverviewFilter {
  return FILTERS.includes(value as OverviewFilter);
}

export const practicePayrollApi = {
  overview: (
    practice: string,
    { scope, q }: { scope?: OverviewScope; q?: string } = {},
  ): Promise<ApiResult<PayrollOverview>> => {
    const params = new URLSearchParams({ practice });
    if (scope) params.set("scope", scope);
    if (q) params.set("q", q);
    return apiRequest<PayrollOverview>(`${OVERVIEW_URL}?${params.toString()}`);
  },
};

/**
 * Where the row's action goes, always inside the organisation (N-10 wireframe 510 marker 6): the
 * existing run of the due period, else a new run with the schedule and period pre-selected, else
 * the payroll settings to set up a pay schedule.
 */
export function actionFor(row: OrgPayrollRow): {
  kind: "continue" | "open" | "run" | "setUp";
  href: string;
} {
  const org = row.organisation.id;
  const next = row.next;
  if (!next) return { kind: "setUp", href: `/o/${org}/payroll/settings#pay-schedules` };
  if (next.run) {
    const kind = ["draft", "calculated"].includes(next.run.status) ? "continue" : "open";
    return { kind, href: `/o/${org}/payroll/runs/${next.run.id}` };
  }
  const params = new URLSearchParams({
    schedule: next.schedule.id,
    period_start: next.period_start,
  });
  return { kind: "run", href: `/o/${org}/payroll/runs/new?${params.toString()}` };
}
