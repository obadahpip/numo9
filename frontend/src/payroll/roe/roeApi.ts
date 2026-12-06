/**
 * Client for the Record of Employment endpoints (N-09-T08): `/api/v1/o/<org>/payroll/roe/` —
 * list / create, `prefill?worker=`, `reference`, `<id>` (GET / PATCH / DELETE), `<id>/pay-periods`,
 * `<id>/payments`, `<id>/ready|draft|submit|amend`, and the downloads `<id>/summary.pdf`,
 * `<id>/export.xml`, `export.xml?ids=`. Money arrives as plain text ("2000.00"); every call
 * resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RoeStatus = "draft" | "ready" | "submitted" | "amended";
export type BlockStatus = "ok" | "warning" | "error";
export type PaymentBlock = "17A" | "17B" | "17C" | "19";

export interface Issue {
  block: string;
  field: string;
  code: string;
  message: string;
  severity: "error" | "warning";
}

export interface Validation {
  valid: boolean;
  errors: number;
  warnings: number;
  blocks: Record<string, { status: BlockStatus; issues: Issue[] }>;
  sections: { key: string; blocks: string[]; status: BlockStatus }[];
}

export interface WorkerRef {
  id: string;
  name: string;
  employee_number: string;
  termination_date: string | null;
}

export interface RoeRow {
  id: string;
  worker: WorkerRef;
  status: RoeStatus;
  status_label: string;
  serial_number: string;
  amends: string | null;
  reason: string;
  last_day_paid: string;
  final_pay_period_end: string;
  due_on: string;
  errors: number;
  warnings: number;
}

export interface RoeFields {
  payroll_reference: string;
  pay_period_type: string;
  first_day_worked: string;
  last_day_paid: string;
  final_pay_period_end: string;
  occupation: string;
  recall_code: string;
  recall_date: string | null;
  insurable_hours: string | null;
  insurable_earnings: string | null;
  reason: string;
  contact_name: string;
  contact_phone: string;
  comments: string;
  language: string;
}

export interface PayPeriod {
  period_number: number;
  amount: string;
}

export interface PaymentLine {
  id?: string;
  block: PaymentBlock;
  code: string;
  start_date: string | null;
  end_date: string | null;
  amount: string;
  period: string;
}

export interface RoeCan {
  edit: boolean;
  ready: boolean;
  draft: boolean;
  submit: boolean;
  amend: boolean;
  delete: boolean;
  export: boolean;
}

export interface RoeDetail extends Omit<RoeRow, "amends"> {
  amends: { id: string; serial_number: string } | null;
  amendment: { id: string } | null;
  fields: RoeFields;
  rule: { hours_periods: number; earnings_periods: number; total_earnings_periods: number } | null;
  pay_periods: PayPeriod[];
  payments: PaymentLine[];
  employer: {
    name: string;
    address: string;
    province: string;
    postal_code: string;
    rp_number: string;
  };
  employee: {
    first_name: string;
    last_name: string;
    address: string;
    province: string;
    postal_code: string;
    sin: string;
  };
  submitted_at: string | null;
  validation: Validation;
  can: RoeCan;
}

export interface Choice {
  value: string;
  label: string;
}

export interface Reference {
  reasons: {
    code: string;
    group: string;
    name: string;
    recall_allowed: boolean;
    needs_comment: boolean;
  }[];
  pay_period_types: {
    code: string;
    name: string;
    periods_per_year: number;
    hours_periods: number;
    earnings_periods: number;
    total_earnings_periods: number;
  }[];
  money_codes: { block: PaymentBlock; code: string; name: string }[];
  blocks: Choice[];
  recall_codes: Choice[];
  languages: Choice[];
  periods: Choice[];
  statuses: Choice[];
  sections: { key: string; blocks: string[] }[];
}

export interface Prefill {
  worker: WorkerRef;
  values: Partial<RoeFields>;
  sources: Record<string, string>;
  payroll_history: boolean;
}

export interface RoeList {
  roes: RoeRow[];
  can: { manage: boolean; export: boolean };
}

export type RoeInput = Partial<RoeFields>;

export function roeUrl(org: string, rest = ""): string {
  return `/api/v1/o/${encodeURIComponent(org)}/payroll/roe/${rest}`;
}

/** Screen links: the ROE form, the new-ROE form for a worker (offboarding entry point). */
export function roeScreenUrl(org: string, id = ""): string {
  return `/o/${org}/payroll/roe${id ? `/${id}` : ""}`;
}

export function newRoeScreenUrl(org: string, worker: string): string {
  return `/o/${org}/payroll/roe/new?worker=${encodeURIComponent(worker)}`;
}

type Answer = ApiResult<RoeDetail | Record<string, unknown>>;

const one = (org: string, id: string, rest = "") => roeUrl(org, `${encodeURIComponent(id)}${rest}`);

export const roeApi = {
  list: (org: string): Promise<ApiResult<RoeList>> => apiRequest<RoeList>(roeUrl(org)),
  reference: (org: string): Promise<ApiResult<Reference>> =>
    apiRequest<Reference>(roeUrl(org, "reference")),
  prefill: (org: string, worker: string): Promise<ApiResult<Prefill>> =>
    apiRequest<Prefill>(roeUrl(org, `prefill?worker=${encodeURIComponent(worker)}`)),
  create: (org: string, body: RoeInput & { worker: string }): Promise<Answer> =>
    apiRequest(roeUrl(org), { method: "POST", body }),
  get: (org: string, id: string): Promise<ApiResult<RoeDetail>> =>
    apiRequest<RoeDetail>(one(org, id)),
  update: (org: string, id: string, body: RoeInput): Promise<Answer> =>
    apiRequest(one(org, id), { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(one(org, id), { method: "DELETE" }),
  payPeriods: (org: string, id: string, pay_periods: PayPeriod[]): Promise<Answer> =>
    apiRequest(one(org, id, "/pay-periods"), { method: "PUT", body: { pay_periods } }),
  payments: (org: string, id: string, payments: PaymentLine[]): Promise<Answer> =>
    apiRequest(one(org, id, "/payments"), { method: "PUT", body: { payments } }),
  action: (
    org: string,
    id: string,
    action: "ready" | "draft" | "submit" | "amend",
    body?: { serial_number: string },
  ): Promise<Answer> => apiRequest(one(org, id, `/${action}`), { method: "POST", body }),
  summaryUrl: (org: string, id: string): string => one(org, id, "/summary.pdf"),
  exportUrl: (org: string, id: string): string => one(org, id, "/export.xml"),
  bulkExportUrl: (org: string, ids: string[]): string =>
    roeUrl(org, `export.xml?ids=${ids.map(encodeURIComponent).join(",")}`),
};

/** The person-readable message of a refusal: `detail`, else the first field message. */
export function refusalMessage(body: unknown): string {
  const refusal = (body ?? {}) as Record<string, unknown>;
  if (typeof refusal.detail === "string" && refusal.detail) return refusal.detail;
  for (const [key, value] of Object.entries(refusal)) {
    if (key === "code" || !Array.isArray(value)) continue;
    const first: unknown = value[0];
    if (typeof first === "string") return first;
    if (first && typeof first === "object" && "message" in first) {
      return String((first as { message: unknown }).message);
    }
  }
  return "";
}
