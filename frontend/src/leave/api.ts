/**
 * Client for the leave API (M-03-T10), under `/api/v1/o/<org>/leave/`: policies, requests (with
 * the live preview and the decisions), the approval inbox, balances and their ledger, manual
 * adjustments and the leave calendar. Every call resolves (never throws on an HTTP error).
 * Decimal amounts come as strings without trailing zeros ("4", "0.5", "-2").
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export const LEAVE_TYPES = [
  "vacation",
  "sick",
  "personal",
  "bereavement",
  "family_responsibility",
  "unpaid",
  "statutory",
] as const;
export type LeaveType = (typeof LEAVE_TYPES)[number];

export type RequestStatus = "draft" | "submitted" | "approved" | "rejected" | "cancelled";
export type Verdict = "ok" | "check" | "fix";

export interface PersonRef {
  id: string;
  name: string;
}

export interface PolicyRef {
  id: string;
  name: string;
  leave_type: LeaveType;
  has_balance: boolean;
  hours_per_day: string;
}

export interface Policy extends PolicyRef {
  accrual_method: "per_period_pct" | "per_hour" | "annual_grant" | "none";
  jurisdiction: string;
  follows_rule: boolean;
  accrual_rate: string | null;
  annual_days: string | null;
  carry_over_cap_days: string | null;
  carry_over_expiry_months: number | null;
  allow_negative: boolean;
  negative_limit_days: string | null;
  keep_service_on_rehire: boolean;
  active: boolean;
  archived: boolean;
}

export interface HolidayNotCounted {
  date: string;
  name: string;
  name_fr: string;
  observed: boolean;
  jurisdiction: string;
}

export interface LeaveRequest {
  id: string;
  worker: PersonRef & { province: string };
  policy: PolicyRef;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  hours: string | null;
  days: string;
  hours_total: string;
  note: string;
  status: RequestStatus;
  submitted_at: string | null;
  submitted_by: string | null;
  decided_at: string | null;
  decided_by: string | null;
  decision_reason: string;
  routed_to: "" | "manager" | "hr";
  approver: string | null;
  allowed_actions: string[];
  created_at: string;
  can_decide?: boolean;
  holidays?: HolidayNotCounted[];
}

export interface InboxFlags {
  department: { id: string; code: string; name: string } | null;
  overlap: string[];
  /** Balance after the request (null for leave without a balance). */
  after: string | null;
  negative: { after: string | null; verdict: Verdict; code: string; limit: string | null } | null;
  holidays: HolidayNotCounted[];
}

export type InboxRow = LeaveRequest & { flags: InboxFlags };
export type InboxTab = "waiting" | "all" | "decided";

export interface InboxAnswer {
  tab: InboxTab;
  is_hr: boolean;
  counts: Record<InboxTab, number>;
  results: InboxRow[];
}

export interface BulkAnswer {
  decision: "approve" | "reject";
  decided: string[];
  failed: { id: string; code: string; detail: string }[];
}

export interface Preview {
  worker: PersonRef;
  policy: PolicyRef & { allow_negative: boolean; negative_limit_days: string | null };
  start_date: string;
  end_date: string;
  calendar_days: number;
  weekend_days: number;
  holidays: HolidayNotCounted[];
  working_dates: string[];
  requested: string;
  requested_hours: string;
  balance: string | null;
  pending: string | null;
  available: string | null;
  after: string | null;
  verdict: Verdict;
  code: string;
  approver: { kind: "manager" | "hr"; name: string | null };
}

export interface PreviewQuery {
  worker: string;
  policy: string;
  start_date: string;
  end_date: string;
  starts_afternoon?: boolean;
  ends_morning?: boolean;
  hours?: string;
  exclude?: string;
}

export interface RequestInput {
  worker: string;
  policy: string;
  start_date: string;
  end_date: string;
  starts_afternoon?: boolean;
  ends_morning?: boolean;
  hours?: string | null;
  note?: string;
  submit?: boolean;
}

export interface Entitlement {
  years_of_service: number;
  pct: string | null;
  per_hour: string | null;
  annual_days: string | null;
  weeks: string | null;
  rule: { jurisdiction: string; source: string; client_confirmed: boolean } | null;
  next_step: {
    on: string;
    years: number;
    pct: string | null;
    weeks: string | null;
    days: string | null;
  } | null;
}

export interface BalanceRow {
  worker: PersonRef;
  policy: PolicyRef;
  days: string;
  hours: string;
  amount: string | null;
  pending: string;
  available: string;
  entries: number;
  entitlement?: Entitlement;
}

export type EntryKind = "accrual" | "taken" | "adjustment" | "carry_over" | "expiry" | "payout";

export interface LedgerEntry {
  id: string;
  kind: EntryKind;
  effective_date: string;
  days: string;
  hours: string;
  amount: string | null;
  reason: string;
  source: string;
  expires_on: string | null;
  request: string | null;
  created_by: string | null;
  created_at: string;
  balance_days?: string;
  balance_hours?: string;
}

export interface StatementAnswer {
  worker: PersonRef;
  policy: PolicyRef;
  year: number | null;
  brought_forward: { days: string; hours: string };
  results: LedgerEntry[];
}

export interface AdjustmentInput {
  worker: string;
  policy: string;
  days?: string | null;
  hours?: string | null;
  effective_date?: string;
  reason: string;
}

export interface CalendarWorker extends PersonRef {
  province: string;
  department: { id: string; code: string; name: string } | null;
}

export interface CalendarEntry {
  id: string;
  worker: string;
  worker_name: string;
  policy: PolicyRef;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  days: string;
  status: RequestStatus;
}

export interface CalendarHoliday {
  jurisdiction: string;
  code: string;
  name: string;
  name_fr: string;
  date: string;
  observed_on: string;
}

export interface CalendarAnswer {
  from: string;
  to: string;
  workers: CalendarWorker[];
  entries: CalendarEntry[];
  holidays: CalendarHoliday[];
  missing_calendars: string[];
}

/** Field errors of a 400 (`{field: [message]}`) or a request-level `{detail, code}`. */
export type LeaveErrors = Record<string, string[] | string>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/leave`;

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const leaveApi = {
  policies: (org: string): Promise<ApiResult<{ results: Policy[] }>> =>
    apiRequest(`${base(org)}/policies`),
  requests: (
    org: string,
    params: { worker?: string; status?: string; from?: string; to?: string } = {},
  ): Promise<ApiResult<{ count: number; results: LeaveRequest[] }>> =>
    apiRequest(`${base(org)}/requests${query(params)}`),
  request: (org: string, id: string): Promise<ApiResult<LeaveRequest>> =>
    apiRequest(`${base(org)}/requests/${id}`),
  create: (org: string, body: RequestInput): Promise<ApiResult<LeaveRequest | LeaveErrors>> =>
    apiRequest(`${base(org)}/requests`, { method: "POST", body }),
  status: (
    org: string,
    id: string,
    action: "submit" | "cancel",
    reason = "",
  ): Promise<ApiResult<LeaveRequest | LeaveErrors>> =>
    apiRequest(`${base(org)}/requests/${id}/status`, { method: "POST", body: { action, reason } }),
  decide: (
    org: string,
    id: string,
    decision: "approve" | "reject",
    reason = "",
  ): Promise<ApiResult<LeaveRequest | LeaveErrors>> =>
    apiRequest(`${base(org)}/requests/${id}/decision`, {
      method: "POST",
      body: { decision, reason },
    }),
  decideMany: (
    org: string,
    ids: string[],
    decision: "approve" | "reject",
    reason = "",
  ): Promise<ApiResult<BulkAnswer | LeaveErrors>> =>
    apiRequest(`${base(org)}/requests/decisions`, {
      method: "POST",
      body: { ids, decision, reason },
    }),
  preview: (org: string, params: PreviewQuery): Promise<ApiResult<Preview | LeaveErrors>> =>
    apiRequest(`${base(org)}/requests/preview${query({ ...params })}`),
  inbox: (org: string, tab: InboxTab = "waiting"): Promise<ApiResult<InboxAnswer>> =>
    apiRequest(`${base(org)}/inbox${query({ tab })}`),
  balances: (
    org: string,
    params: { worker?: string; policy?: string; as_of?: string } = {},
  ): Promise<ApiResult<{ as_of: string; results: BalanceRow[] }>> =>
    apiRequest(`${base(org)}/balances${query(params)}`),
  statement: (
    org: string,
    worker: string,
    policy: string,
    year?: number,
  ): Promise<ApiResult<StatementAnswer>> =>
    apiRequest(`${base(org)}/balances/statement${query({ worker, policy, year })}`),
  adjust: (
    org: string,
    body: AdjustmentInput,
  ): Promise<ApiResult<(LedgerEntry & { balance: BalanceRow }) | LeaveErrors>> =>
    apiRequest(`${base(org)}/adjustments`, { method: "POST", body }),
  calendar: (
    org: string,
    params: { from: string; to: string; department?: string; worker?: string; status?: string },
  ): Promise<ApiResult<CalendarAnswer>> => apiRequest(`${base(org)}/calendar${query(params)}`),
};

/** The first message of a field (or the request-level detail) of an error body. */
export function errorText(body: unknown, field?: string): string {
  if (!body || typeof body !== "object") return "";
  const errors = body as LeaveErrors;
  const pick = (value: string[] | string | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  if (field) return pick(errors[field]);
  if (typeof errors.detail === "string") return errors.detail;
  const first = Object.values(errors)[0];
  return pick(first);
}
