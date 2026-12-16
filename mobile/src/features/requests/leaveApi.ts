// Y-03-T10…T13: the employee's leave — GET /api/v1/me/employee/leave (balances at the end of
// ?year=, the leave types you may request, your requests), GET …/leave/preview (working days
// without weekends and provincial statutory holidays, balance verdict, overlap / past-dated
// checks), GET/POST …/leave/requests, GET …/leave/requests/{id}, POST …/requests/{id}/cancel.
// The OpenAPI document types these bodies as plain objects (the M-03 shapes), so they are
// declared here from numo9.leave.api (request_body, balance_row, policy_body, preview_body).
import { useQuery } from "@tanstack/react-query";

import { unwrap, type ApiClient } from "@/api";
import { useEmployeeOrg } from "@/features/pay/api";
import { orgKey, staleTimeFor, userKey } from "@/query";
import { useApi } from "@/shell/api";

export type LeaveStatus = "draft" | "submitted" | "approved" | "rejected" | "cancelled";

export interface LeavePolicyRef {
  id: string;
  name: string;
  leave_type: string;
  has_balance: boolean;
  hours_per_day: string | null;
}

export interface LeavePolicy extends LeavePolicyRef {
  accrual_method: string;
  accrual_rate: string | null;
  annual_days: string | null;
  jurisdiction: string;
  vacation_pay_mode?: string;
  allow_negative: boolean;
  negative_limit_days: string | null;
}

export interface LeaveEntitlement {
  years_of_service: number;
  pct: string | null;
  per_hour: string | null;
  annual_days: string | null;
  weeks: string | null;
  next_step: { on: string; years: number; pct: string | null; weeks: string | null } | null;
}

export interface LeaveBalance {
  policy: LeavePolicyRef;
  days: string | null;
  hours: string | null;
  amount: string | null;
  pending: string | null;
  available: string | null;
  entitlement?: LeaveEntitlement | null;
}

export interface LeaveRequestBody {
  id: string;
  policy: LeavePolicyRef;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  hours: string | null;
  days: string | null;
  note: string;
  status: LeaveStatus;
  submitted_at: string | null;
  decided_at: string | null;
  decided_by: string | null;
  decision_reason: string;
  approver: string | null;
  allowed_actions: string[];
  created_at: string;
  holidays?: LeaveHoliday[];
  attachments?: { id: string; name: string }[];
}

export interface LeaveHoliday {
  date: string;
  name: string;
  name_fr: string;
  observed: boolean;
}

export interface LeaveOverview {
  as_of: string;
  year: number;
  years: number[];
  policies: LeavePolicy[];
  balances: LeaveBalance[];
  requests: LeaveRequestBody[];
}

export type Verdict = "ok" | "check" | "fix";

export interface LeaveCheck {
  code: "leave.request.overlap" | "leave.request.past_dated" | string;
  verdict: Verdict;
  requests?: {
    id: string;
    start_date: string;
    end_date: string;
    status: LeaveStatus;
    policy: string;
  }[];
}

export interface LeavePreview {
  policy: LeavePolicyRef & { allow_negative: boolean; negative_limit_days: string | null };
  start_date: string;
  end_date: string;
  calendar_days: number;
  weekend_days: number;
  holidays: LeaveHoliday[];
  working_dates: string[];
  requested: string;
  requested_hours: string | null;
  balance: string | null;
  pending: string | null;
  available: string | null;
  after: string | null;
  verdict: Verdict;
  code: string;
  approver: { kind: "manager" | "hr"; name: string | null };
  checks: LeaveCheck[];
}

export interface LeaveInput {
  policy: string;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  note: string;
  attachments?: string[];
}

const header = (org: string) => ({ "X-Numo9-Org": org });

export const leaveKeys = {
  all: (org: string) => orgKey(org, "me", "employee", "leave"),
  overview: (org: string, year: number | null) =>
    orgKey(org, "me", "employee", "leave", "overview", year ?? "current"),
  request: (org: string, id: string) => orgKey(org, "me", "employee", "leave", "request", id),
  preview: (org: string, input: Omit<LeaveInput, "note" | "attachments">) =>
    orgKey(org, "me", "employee", "leave", "preview", input),
};

export async function fetchLeave(
  api: ApiClient,
  org: string,
  year: number | null,
): Promise<LeaveOverview> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/leave", {
      params: { header: header(org), query: year ? { year } : undefined },
    }),
  );
  return body as unknown as LeaveOverview;
}

export async function fetchLeaveRequest(
  api: ApiClient,
  org: string,
  id: string,
): Promise<LeaveRequestBody> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/leave/requests/{public_id}", {
      params: { header: header(org), path: { public_id: id } },
    }),
  );
  return body as unknown as LeaveRequestBody;
}

export async function fetchLeavePreview(
  api: ApiClient,
  org: string,
  input: Omit<LeaveInput, "note" | "attachments">,
): Promise<LeavePreview> {
  const body = await unwrap(
    api.GET("/api/v1/me/employee/leave/preview", {
      params: {
        header: header(org),
        query: {
          policy: input.policy,
          start_date: input.start_date,
          end_date: input.end_date,
          starts_afternoon: input.starts_afternoon,
          ends_morning: input.ends_morning,
        },
      },
    }),
  );
  return body as unknown as LeavePreview;
}

export async function createLeaveRequest(
  api: ApiClient,
  org: string,
  input: LeaveInput,
  headers?: Record<string, string>,
): Promise<LeaveRequestBody> {
  const body = await unwrap(
    api.POST("/api/v1/me/employee/leave/requests", {
      params: { header: header(org) },
      body: { ...input, submit: true },
      headers,
    }),
  );
  return body as unknown as LeaveRequestBody;
}

export async function cancelLeaveRequest(
  api: ApiClient,
  org: string,
  id: string,
): Promise<LeaveRequestBody> {
  const body = await unwrap(
    api.POST("/api/v1/me/employee/leave/requests/{public_id}/cancel", {
      params: { header: header(org), path: { public_id: id } },
      body: { reason: "" },
    }),
  );
  return body as unknown as LeaveRequestBody;
}

const none = (what: string) => userKey("me", "employee", "leave", what, "none");

/** Balances (at the end of `year`, or today), leave types and requests. */
export function useLeave(year: number | null = null) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId ? leaveKeys.overview(orgId, year) : none("overview"),
    queryFn: () => fetchLeave(api, orgId as string, year),
    enabled: !!orgId,
    staleTime: staleTimeFor("list"),
  });
}

export function useLeaveRequest(id: string | undefined) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && id ? leaveKeys.request(orgId, id) : none("request"),
    queryFn: () => fetchLeaveRequest(api, orgId as string, id as string),
    enabled: !!orgId && !!id,
    staleTime: staleTimeFor("detail"),
  });
}

/** The working-days preview of the form (refetched as the dates change; never persisted). */
export function useLeavePreview(input: Omit<LeaveInput, "note" | "attachments"> | null) {
  const api = useApi();
  const { orgId } = useEmployeeOrg();
  return useQuery({
    queryKey: orgId && input ? leaveKeys.preview(orgId, input) : none("preview"),
    queryFn: () => fetchLeavePreview(api, orgId as string, input as LeaveInput),
    enabled: !!orgId && !!input,
    staleTime: staleTimeFor("live"),
    meta: { persist: false },
    placeholderData: (previous) => previous,
  });
}

/** A day count from the API ("2.5") as a number for ICU plurals. */
export function days(value: string | null | undefined): number {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}
