/**
 * Client for the pay schedules API (N-02-T13): `GET/POST /api/v1/o/<org>/payroll/schedules`,
 * `POST …/schedules/preview` (nothing saved), `GET/PATCH/DELETE …/schedules/<id>`,
 * `GET …/schedules/<id>/periods`. Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type Frequency = "weekly" | "biweekly" | "semi_monthly" | "monthly";
export type HolidayRule = "previous" | "next" | "none";
export const FREQUENCIES: readonly Frequency[] = ["weekly", "biweekly", "semi_monthly", "monthly"];
export const HOLIDAY_RULES: readonly HolidayRule[] = ["previous", "next", "none"];

/** One pay period (``numo9.payroll.periods.PayPeriod.as_dict``). */
export interface PayPeriod {
  start: string;
  end: string;
  nominal_pay_date: string;
  pay_date: string;
  moved_because: "" | "weekend" | "holiday";
  holiday: string;
  calendar_missing: boolean;
  number: number;
  pay_dates_in_year: number;
  periods_per_year: number;
  adjusted: boolean;
  extra: boolean;
  days: number;
}

export interface ScheduleInput {
  name: string;
  frequency: Frequency;
  anchor_date: string;
  pay_date_offset_days: number;
  holiday_rule: HolidayRule;
  holiday_jurisdiction: string;
  active: boolean;
}

export interface PaySchedule extends ScheduleInput {
  id: string | null;
  frequency_label: string;
  periods_per_year: number;
  jurisdiction_used: string;
  archived: boolean;
  employees?: number;
  has_runs?: boolean;
  upcoming: PayPeriod[];
  extra_period_years: number[];
}

export type FieldErrors = Partial<Record<keyof ScheduleInput | "non_field_errors", string[]>>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll/schedules`;

export const scheduleApi = {
  list: (org: string): Promise<ApiResult<{ results: PaySchedule[] }>> => apiRequest(base(org)),
  create: (org: string, body: ScheduleInput): Promise<ApiResult<PaySchedule | FieldErrors>> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (
    org: string,
    id: string,
    body: Partial<ScheduleInput>,
  ): Promise<ApiResult<PaySchedule | FieldErrors>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  archive: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
  preview: (
    org: string,
    body: Partial<ScheduleInput>,
  ): Promise<ApiResult<PaySchedule | FieldErrors>> =>
    apiRequest(`${base(org)}/preview`, { method: "POST", body }),
  periods: (
    org: string,
    id: string,
    query: { year?: number; from?: string; count?: number },
  ): Promise<ApiResult<{ results: PayPeriod[]; pay_dates?: number; extra?: boolean }>> => {
    const params = new URLSearchParams();
    if (query.year) params.set("year", String(query.year));
    if (query.from) params.set("from", query.from);
    if (query.count) params.set("count", String(query.count));
    return apiRequest(`${base(org)}/${encodeURIComponent(id)}/periods?${params.toString()}`);
  },
};

export function isSchedule(body: unknown): body is PaySchedule {
  return typeof body === "object" && body !== null && "upcoming" in body;
}
