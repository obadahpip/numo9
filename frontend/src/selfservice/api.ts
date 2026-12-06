/**
 * Client for the employee self-service API (M-06-T03, `numo9/people/me_api.py`), under
 * `/api/v1/o/<org>/me/`: who you are here with the home cards, your pay stubs and slips, your
 * leave, expense claims and time, your profile. Every row is the signed-in person's own (the
 * server scopes them); every call resolves (never throws on an HTTP error). Leave amounts come as
 * strings without trailing zeros ("10", "0.5"); money with two decimals.
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { BalanceRow, LeaveRequest, Policy, Preview, PreviewQuery } from "@/leave/api";
import type { ClaimRow, ClaimStatus, ExpenseClaim } from "@/purchases/expenses/api";

export type Access = "full" | "read_only" | "none";
export type Section = "pay" | "leave" | "claims" | "timesheets" | "documents" | "profile";

export interface MePerson {
  id: string;
  name: string;
  legal_name: string;
  preferred_name: string;
  employee_number: string;
  type: "employee" | "contractor";
  status: "draft" | "active" | "on_leave" | "terminated";
  language: string;
  hire_date: string;
  termination_date: string | null;
}

export interface StubRow {
  id: string;
  pay_date: string;
  period_start: string;
  period_end: string;
  run_type: string;
  run_type_label: string;
  run_number: string;
  gross: string;
  benefits: string;
  deductions: string;
  net: string;
  hours: string;
  /** The issued N-05 stub of the line (current, ready version), if it was made yet. */
  stub?: StubRef | null;
  pdf_available: boolean;
}

export interface StubRef {
  id: string;
  version: number;
  reissued: boolean;
  reason: string;
  generated_at: string | null;
  language: string;
}

export interface StubItem {
  code: string;
  kind: string;
  label: string;
  quantity: string | null;
  rate: string | null;
  amount: string;
}

/**
 * One pay stub (M-06-T03 `me/pay-stubs/<id>`): the posted line's figures = the register's. The
 * sections replace the row's `benefits` / `deductions` amounts; their totals are in `totals`.
 */
export interface StubDetailBody extends Omit<StubRow, "benefits" | "deductions"> {
  earnings: StubItem[];
  benefits: StubItem[];
  deductions: StubItem[];
  reimbursements: StubItem[];
  totals: { benefits: string; deductions: string };
  year_to_date: {
    year: number;
    gross: string;
    net: string;
    deductions: string;
    statutory: Record<string, string>;
  };
  deposit: string;
  pay_method: string;
}

/** A signed, 5-minute link to a PDF (stub or slip). */
export interface PdfLink {
  url: string;
  expires_at: string;
  name: string;
  version?: number;
}

export type MeSlipType = "t4" | "t4a" | "rl1" | "t5";

export interface SlipRow {
  id: string;
  tax_year: number;
  slip_type: MeSlipType;
  report_type: "original" | "amended" | "cancelled";
  province: string;
  issued_at?: string | null;
  pdf_available: boolean;
}

export interface SlipDetail extends SlipRow {
  boxes: Record<string, string>;
  /** Each box's name in the person's language. */
  box_labels?: Record<string, string>;
}

export interface MeCards {
  latest_pay?: StubRow | null;
  vacation?: {
    policy: { id: string; name: string };
    days: string;
    pending: string;
    available: string;
  } | null;
  documents: { slips?: number; latest_slip_year?: number | null; to_acknowledge?: number };
  claims?: { draft: number; submitted: number };
  timesheet?: { from: string; to: string; minutes: number; drafts: number };
}

export interface Me {
  organisation: { id: string; name: string };
  worker: MePerson;
  access: Access;
  access_until: string | null;
  tour_completed: boolean;
  sections: Record<Section, boolean>;
  cards: MeCards;
}

export interface MeLeave {
  as_of: string;
  policies: Policy[];
  balances: BalanceRow[];
  requests: LeaveRequest[];
}

export interface MeLeaveInput {
  policy: string;
  start_date: string;
  end_date: string;
  starts_afternoon: boolean;
  ends_morning: boolean;
  hours: string | null;
  note: string;
  submit?: boolean;
}

export interface MeClaims {
  counts: Record<ClaimStatus, number>;
  results: ClaimRow[];
}

/** Field errors (`{field: [message]}`) or a request-level `{detail, code}`. */
export type MeErrors = Record<string, string[] | string>;

export const meBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/me`;

function query(params: Record<string, string | number | boolean | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "" || value === false) continue;
    search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const meApi = {
  me: (org: string): Promise<ApiResult<Me | MeErrors>> => apiRequest(meBase(org)),
  stubs: (
    org: string,
    year?: number,
  ): Promise<ApiResult<{ years: number[]; results: StubRow[] }>> =>
    apiRequest(`${meBase(org)}/pay-stubs${query({ year })}`),
  stub: (org: string, id: string): Promise<ApiResult<StubDetailBody | MeErrors>> =>
    apiRequest(`${meBase(org)}/pay-stubs/${id}`),
  stubPdf: (org: string, id: string): Promise<ApiResult<PdfLink | MeErrors>> =>
    apiRequest(`${meBase(org)}/pay-stubs/${id}/pdf?download=1`),
  slips: (org: string): Promise<ApiResult<{ results: SlipRow[] }>> =>
    apiRequest(`${meBase(org)}/slips`),
  slip: (org: string, id: string): Promise<ApiResult<SlipDetail | MeErrors>> =>
    apiRequest(`${meBase(org)}/slips/${id}`),
  slipPdf: (org: string, id: string): Promise<ApiResult<PdfLink | MeErrors>> =>
    apiRequest(`${meBase(org)}/slips/${id}/pdf?download=1`),
  leave: (org: string): Promise<ApiResult<MeLeave>> => apiRequest(`${meBase(org)}/leave`),
  createLeave: (org: string, body: MeLeaveInput): Promise<ApiResult<LeaveRequest | MeErrors>> =>
    apiRequest(`${meBase(org)}/leave/requests`, { method: "POST", body }),
  cancelLeave: (
    org: string,
    id: string,
    reason = "",
  ): Promise<ApiResult<LeaveRequest | MeErrors>> =>
    apiRequest(`${meBase(org)}/leave/requests/${id}/cancel`, { method: "POST", body: { reason } }),
  previewLeave: (
    org: string,
    params: Omit<PreviewQuery, "worker">,
  ): Promise<ApiResult<Preview | MeErrors>> =>
    apiRequest(`${meBase(org)}/leave/preview${query({ ...params })}`),
  claims: (org: string): Promise<ApiResult<MeClaims>> => apiRequest(`${meBase(org)}/claims`),
  claim: (org: string, id: string): Promise<ApiResult<ExpenseClaim>> =>
    apiRequest(`${meBase(org)}/claims/${id}`),
};

/** The first message of a field (or the request-level detail) of an error body. */
export function meError(body: unknown, field?: string): string {
  if (!body || typeof body !== "object") return "";
  const errors = body as MeErrors;
  const pick = (value: string[] | string | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  if (field) return pick(errors[field]);
  if (typeof errors.detail === "string") return errors.detail;
  return pick(Object.values(errors)[0]);
}

/** Code of a refusal body (`self_service.not_linked`, `self_service.ended`…). */
export function meCode(body: unknown): string {
  return body && typeof body === "object" && typeof (body as MeErrors).code === "string"
    ? ((body as MeErrors).code as string)
    : "";
}

export const isMe = (body: unknown): body is Me =>
  Boolean(body && typeof body === "object" && "worker" in (body as object));
