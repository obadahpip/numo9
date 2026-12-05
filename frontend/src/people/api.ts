/**
 * Client for the workers API (M-01-T10), under `/api/v1/o/<org>/people/workers`. Every call
 * resolves (never throws on an HTTP error). Shapes mirror `summary` / `detail` in
 * backend/numo9/people/api.py. The SIN and bank numbers only ever arrive masked; the clear value
 * comes from the audited reveal endpoints (MaskedField, M-01-T13).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type WorkerType = "employee" | "contractor";
export type WorkerStatus = "draft" | "active" | "on_leave" | "terminated";
export type PayMethod = "direct_deposit" | "cheque";
export type StatusAction = "activate" | "start_leave" | "end_leave" | "terminate" | "rehire";

export const WORKER_STATUSES: readonly WorkerStatus[] = [
  "draft",
  "active",
  "on_leave",
  "terminated",
];
export const PROVINCES = [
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
] as const;
export type Province = (typeof PROVINCES)[number];

export interface Masked {
  masked: string;
  has_value: boolean;
  temporary?: boolean;
}

/** A row of the worker list. */
export interface WorkerRow {
  id: string;
  employee_number: string;
  display_name: string;
  legal_first_name: string;
  legal_last_name: string;
  preferred_name: string;
  type: WorkerType;
  status: WorkerStatus;
  province_of_employment: Province;
  email: string;
  hire_date: string;
  termination_date: string | null;
  pay_method: PayMethod;
  sin: Masked;
  url: string;
}

export interface WorkerPage {
  count: number;
  results: WorkerRow[];
  next_offset: number | null;
  counts: Record<WorkerType, number>;
}

export interface Worker {
  id: string;
  type: WorkerType;
  employee_number: string;
  legal_first_name: string;
  legal_last_name: string;
  preferred_name: string;
  display_name: string;
  date_of_birth: string | null;
  language: "en-ca" | "fr-ca";
  email: string;
  phone: string;
  address_line1: string;
  address_line2: string;
  city: string;
  province: Province | "";
  postal_code: string;
  province_of_employment: Province;
  is_quebec: boolean;
  hire_date: string;
  termination_date: string | null;
  status: WorkerStatus;
  pay_method: PayMethod;
  sin_expiry: string | null;
  contact: { id: string; name: string } | null;
  sin: Masked;
  bank: Masked;
  province_history: { province: Province; effective_from: string; effective_to: string | null }[];
  employment_periods: {
    start_date: string;
    end_date: string | null;
    termination_reason: string;
  }[];
  allowed_actions: StatusAction[];
  archived: boolean;
  url: string;
}

/** What the forms send (every field optional on PATCH). */
export type WorkerInput = Partial<
  Pick<
    Worker,
    | "type"
    | "employee_number"
    | "legal_first_name"
    | "legal_last_name"
    | "preferred_name"
    | "date_of_birth"
    | "language"
    | "email"
    | "phone"
    | "address_line1"
    | "address_line2"
    | "city"
    | "province"
    | "postal_code"
    | "province_of_employment"
    | "hire_date"
    | "termination_date"
    | "pay_method"
    | "sin_expiry"
  >
> & {
  sin?: string;
  bank?: { institution: string; transit: string; account: string } | null;
  province_effective_from?: string;
  status?: WorkerStatus;
};

export interface ListQuery {
  q?: string;
  statuses?: WorkerStatus[];
  type?: WorkerType | null;
  province?: Province | null;
  archived?: boolean;
  ordering?: string;
  limit?: number;
  offset?: number;
}

export type FieldErrors = Record<string, string[]>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/people/workers`;

export function listParams(query: ListQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.q) params.set("q", query.q);
  if (query.statuses?.length) params.set("status", query.statuses.join(","));
  if (query.type) params.set("type", query.type);
  if (query.province) params.set("province", query.province);
  if (query.archived) params.set("archived", "true");
  if (query.ordering) params.set("ordering", query.ordering);
  if (query.limit !== undefined) params.set("limit", String(query.limit));
  if (query.offset) params.set("offset", String(query.offset));
  return params;
}

export function workerUrl(org: string, id: string): string {
  return `/o/${org}/people/employees/${id}`;
}

export function newWorkerUrl(org: string): string {
  return `/o/${org}/people/employees/new`;
}

export const workersApi = {
  list: (org: string, query: ListQuery): Promise<ApiResult<WorkerPage>> =>
    apiRequest(`${base(org)}?${listParams(query).toString()}`),
  exportUrl: (org: string, query: ListQuery, columns: string[], fileType: "csv" | "xlsx") => {
    const params = listParams({ ...query, limit: undefined, offset: undefined });
    params.set("file_type", fileType);
    params.set("columns", columns.join(","));
    return `${base(org)}/export?${params.toString()}`;
  },
  get: (org: string, id: string): Promise<ApiResult<Worker>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`),
  create: (org: string, body: WorkerInput): Promise<ApiResult<Worker>> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: WorkerInput): Promise<ApiResult<Worker>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  archive: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
  status: (
    org: string,
    id: string,
    body: { action: StatusAction; day?: string; reason?: string },
  ): Promise<ApiResult<Worker>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/status`, { method: "POST", body }),
  revealSin: (org: string, id: string): Promise<ApiResult<{ value: string }>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/reveal-sin`, { method: "POST" }),
  revealBank: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ institution: string; transit: string; account: string }>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/reveal-bank`, { method: "POST" }),
};

/** The worker import's answer (M-01-T15): mapping used, fields and the per-row report. */
export interface ImportAnswer {
  headers: string[];
  columns: Record<string, string>;
  fields: { key: string; label: string; match_key: boolean; required: boolean }[];
  applied: boolean;
  counts: Record<"create" | "update" | "unchanged" | "error", number>;
  rows: {
    row: number;
    key: string;
    action: "create" | "update" | "unchanged" | "error";
    label: string;
    changes: Record<string, unknown[]>;
    errors: { field: string; code: string; message: string }[];
  }[];
}

export function importWorkers(
  org: string,
  file: File,
  columns: Record<string, string> | null,
  apply: boolean,
): Promise<ApiResult<ImportAnswer>> {
  const form = new FormData();
  form.append("file", file);
  if (columns) form.append("columns", JSON.stringify(columns));
  if (apply) form.append("apply", "true");
  return apiRequest(`${base(org)}/import`, { method: "POST", body: form });
}
