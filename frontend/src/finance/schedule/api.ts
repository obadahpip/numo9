/**
 * Client for the amortisation schedule API (FN-02-T14), under
 * `/api/v1/o/<org>/finance/loans/<id>/`. Every call resolves (never throws on an HTTP error).
 * Shapes mirror `backend/numo9/finance/schedule_api.py`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { Continuation } from "./engine";

export type LineStatus = "scheduled" | "posted" | "skipped";
export type EventKind = "rate_change" | "extra_payment" | "payment_holiday" | "restructure";

export interface JournalRef {
  id: string;
  number: string;
  date: string;
  status: string;
}

export interface ScheduleLine {
  n: number;
  due: string;
  date: string;
  opening: string;
  payment: string;
  extra: string;
  interest: string;
  principal: string;
  closing: string;
  cumulative_interest: string;
  status: LineStatus;
  negative_amortisation: boolean;
  posted_journal: JournalRef | null;
  draws: string | null;
  repayments: string | null;
}

export interface ScheduleSummary {
  as_of: string;
  payment: string | null;
  count: number;
  final_payment: string | null;
  payoff_date: string | null;
  total_interest: string;
  total_principal: string;
  total_paid: string;
  total_cost: string;
  fiscal_year_start: string;
  interest_ytd_calendar: string;
  interest_ytd_fiscal: string;
  interest_remaining: string;
  remaining_payments: number;
  balance: string;
  next_payment_date: string | null;
  next_payment: string | null;
}

export interface ScheduleVersionRef {
  version: number;
  reason: string;
  active: boolean;
  created_at: string;
  created_by: string | null;
}

export interface Schedule {
  loan: { id: string; label: string; status: string };
  currency: string;
  nominal_annual_rate: string;
  kind: "periodic" | "revolving";
  version: ScheduleVersionRef | null;
  versions: number;
  summary: ScheduleSummary;
  lines: ScheduleLine[];
  negative_amortisation: boolean;
}

export interface Totals {
  count: number;
  total_interest: string;
  total_paid: string;
  final_payment: string;
  payoff_date: string | null;
}

export interface TotalsDelta {
  count: number;
  total_interest: string;
  total_paid: string;
  payoff_days: number | null;
}

export interface LineChange {
  n: number;
  kind: "changed" | "added" | "removed";
  fields: string[];
  before: ScheduleLine | null;
  after: ScheduleLine | null;
}

export interface ScheduleDiff {
  changes: LineChange[];
  first_changed: number | null;
  before: Totals;
  after: Totals;
  delta: TotalsDelta;
  interest_saved: string;
}

export interface ScheduleEventRef {
  kind: EventKind;
  date: string;
  from_n: number;
  amount: string | null;
  recurring: boolean;
  until: string | null;
  payments: number | null;
  new_rate: string | null;
  payment_type: string | null;
  payment_amount: string | null;
}

export interface ScheduleVersion extends ScheduleVersionRef {
  event: ScheduleEventRef | null;
  totals: Totals;
  delta: TotalsDelta | null;
  changed_lines: number;
}

/** A recalculation event as the dialogs send it (`RecalculationSerializer`). */
export interface RecalculationInput {
  kind: EventKind;
  date: string;
  new_rate?: string;
  amount?: string;
  recurring?: boolean;
  until?: string | null;
  payments?: number;
  reason?: string;
}

export interface Recalculation {
  kept: number;
  from_n: number;
  diff: ScheduleDiff;
  lines: ScheduleLine[];
  version: ScheduleVersionRef | null;
}

export interface WhatIf {
  extra: string;
  kept: number;
  interest_saved: string;
  payments_saved: number;
  payoff_date: string | null;
  payoff_date_before: string | null;
  total_interest: string;
  total_interest_before: string;
  start: Continuation;
  lines: ScheduleLine[];
}

/** Refusals: `{field: [message]}` (400) or `{code, detail}` (409). */
export interface ScheduleRefusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
const loan = (org: string, id: string) => `/api/v1/o/${enc(org)}/finance/loans/${enc(id)}`;

function query(params: Record<string, string | number | null | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

/** The export download URL (a plain link: the browser sends the session cookie). */
export function scheduleExportUrl(
  org: string,
  id: string,
  format: "pdf" | "xlsx",
  version?: number,
): string {
  return `${loan(org, id)}/schedule/export${query({ export: format, version })}`;
}

export const scheduleApi = {
  get: (
    org: string,
    id: string,
    options: { asOf?: string; version?: number } = {},
  ): Promise<ApiResult<Schedule & ScheduleRefusal>> =>
    apiRequest(
      `${loan(org, id)}/schedule${query({ as_of: options.asOf, version: options.version })}`,
    ),
  versions: (org: string, id: string): Promise<ApiResult<{ results: ScheduleVersion[] }>> =>
    apiRequest(`${loan(org, id)}/schedule/versions`),
  preview: (
    org: string,
    id: string,
    body: RecalculationInput,
  ): Promise<ApiResult<Recalculation & ScheduleRefusal>> =>
    apiRequest(`${loan(org, id)}/recalculate/preview`, { method: "POST", body }),
  commit: (
    org: string,
    id: string,
    body: RecalculationInput,
  ): Promise<ApiResult<Recalculation & ScheduleRefusal>> =>
    apiRequest(`${loan(org, id)}/recalculate`, { method: "POST", body }),
  whatIf: (
    org: string,
    id: string,
    extra: string,
    asOf?: string,
  ): Promise<ApiResult<WhatIf & ScheduleRefusal>> =>
    apiRequest(`${loan(org, id)}/what-if${query({ extra, as_of: asOf })}`),
};
