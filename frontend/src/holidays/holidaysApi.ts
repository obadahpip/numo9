/**
 * Client for the statutory holiday endpoints (N-13-T10) under `/api/v1/o/<org>/payroll/`: the
 * organisation's holiday calendar and its own changes, and the pay run's "Statutory holidays in
 * this period" panel with the attendance an officer records. Money arrives as text ("180.00");
 * every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export const JURISDICTIONS = [
  "AB",
  "BC",
  "MB",
  "NB",
  "NL",
  "NS",
  "NT",
  "NU",
  "ON",
  "PE",
  "QC",
  "SK",
  "YT",
  "FED",
] as const;
export type Jurisdiction = (typeof JURISDICTIONS)[number];

export interface CalendarHoliday {
  code: string;
  name: string;
  date: string;
  observed_on: string;
  moved: boolean;
  origin: "platform" | "organisation";
  /** The organisation change's id (its own holidays). */
  change: string | null;
  reason: string;
}

export interface HolidayChange {
  id: string;
  jurisdiction: string;
  action: "add" | "hide";
  code: string;
  name: string;
  name_fr: string;
  date: string;
  observed_on: string | null;
  reason: string;
}

export interface HolidayCalendar {
  jurisdiction: string;
  jurisdiction_label: string;
  year: number;
  calendar: {
    source: string;
    note: string;
    client_confirmed: boolean;
    confirmed_on: string | null;
  } | null;
  missing: { code: string; detail: string } | null;
  holidays: CalendarHoliday[];
  hidden: HolidayChange[];
  years: number[];
}

export interface PanelReason {
  code: string;
  message: string;
  day: string | null;
}

export interface PanelRow {
  line: number;
  worker: { id: string; name: string };
  province: string;
  holiday: string;
  holiday_name: string;
  status: "eligible" | "not_eligible" | "pending" | "no_rule";
  eligible: boolean;
  reasons: PanelReason[];
  formula: string;
  computed: string | null;
  holiday_pay: string;
  in_salary: boolean;
  hours_worked: string;
  premium: string;
  premium_formula: string;
  substitute_day: boolean;
  substitute_allowed: boolean;
  absent_days: string[];
  rule: { jurisdiction: string; variant: string; source: string; client_confirmed: boolean } | null;
}

export interface StatHolidayPanelData {
  run: string;
  status: string;
  stale: boolean;
  editable: boolean;
  period_start: string;
  period_end: string;
  holidays: {
    date: string;
    observed_on: string;
    name: string;
    code: string;
    provinces: string[];
  }[];
  missing_calendars: { jurisdiction: string; year: number }[];
  no_rule: string[];
  unconfirmed: string[];
  rows: PanelRow[];
  eligible: number;
  totals: { holiday_pay: string; in_salary: string; premium: string };
}

export interface AttendanceInput {
  worker: string;
  holiday: string;
  hours_worked?: string;
  substitute_day?: boolean;
  absent_days?: string[];
}

export type Body = Record<string, unknown>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll`;

export function calendarUrl(org: string, jurisdiction: string, year: number): string {
  const query = new URLSearchParams({ jurisdiction, year: String(year) });
  return `${base(org)}/holidays?${query.toString()}`;
}

export function changesUrl(org: string, id = ""): string {
  return id
    ? `${base(org)}/holidays/changes/${encodeURIComponent(id)}`
    : `${base(org)}/holidays/changes`;
}

export function panelUrl(org: string, run: string): string {
  return `${base(org)}/runs/${encodeURIComponent(run)}/stat-holidays`;
}

export const holidaysApi = {
  calendar: (
    org: string,
    jurisdiction: string,
    year: number,
  ): Promise<ApiResult<HolidayCalendar>> =>
    apiRequest<HolidayCalendar>(calendarUrl(org, jurisdiction, year)),
  addChange: (org: string, body: Body): Promise<ApiResult<HolidayChange | Body>> =>
    apiRequest<HolidayChange | Body>(changesUrl(org), { method: "POST", body }),
  updateChange: (org: string, id: string, body: Body): Promise<ApiResult<HolidayChange | Body>> =>
    apiRequest<HolidayChange | Body>(changesUrl(org, id), { method: "PATCH", body }),
  removeChange: (org: string, id: string): Promise<ApiResult<Body>> =>
    apiRequest<Body>(changesUrl(org, id), { method: "DELETE" }),
  panel: (org: string, run: string): Promise<ApiResult<StatHolidayPanelData>> =>
    apiRequest<StatHolidayPanelData>(panelUrl(org, run)),
  attendance: (
    org: string,
    run: string,
    body: AttendanceInput,
  ): Promise<ApiResult<StatHolidayPanelData | Body>> =>
    apiRequest<StatHolidayPanelData | Body>(`${panelUrl(org, run)}/attendance`, {
      method: "PUT",
      body,
    }),
};

/** Field errors of a 400 answer: `{field: first message}` (and `detail` under "_"). */
export function fieldErrors(body: unknown): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries((body ?? {}) as Body)) {
    if (Array.isArray(value) && typeof value[0] === "string") out[key] = value[0];
    else if (key === "detail" && typeof value === "string") out._ = value;
  }
  return out;
}

export function isPanel(body: unknown): body is StatHolidayPanelData {
  return Boolean(body && typeof body === "object" && Array.isArray((body as Body).rows));
}
