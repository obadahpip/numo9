/**
 * Client for the pay stub, tie-out and register endpoints (N-05-T08):
 * `GET|POST /api/v1/o/<org>/payroll/runs/<id>/stubs`, `GET …/payroll/stubs/<id>` (+ `/pdf`,
 * `POST /reissue` — N-05-T10), `POST …/runs/<id>/tieout`, `GET …/payroll/reports/register`.
 * Money arrives as plain text ("1892.57"); every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type StubStatus = "pending" | "ready" | "failed";

export interface StubRow {
  id: string;
  worker: { id: string; name: string; employee_number: string };
  line: number;
  version: number;
  versions: number;
  is_current: boolean;
  status: StubStatus;
  status_label: string;
  error: string;
  language: string;
  net: string;
  file_name: string;
  generated_at: string | null;
  reason: string;
}

export interface StubBatch {
  id: string;
  kind: "initial" | "reissue";
  status: "queued" | "running" | "done" | "partial" | "failed";
  status_label: string;
  total: number;
  ready: number;
  failed: number;
  chunks: number;
  job: string | null;
  created_by: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface TieOutRow {
  account: number;
  code: string;
  name: string;
  register: string;
  journal: string;
  difference: string;
}

export interface TieOut {
  status: "ok" | "failed";
  status_label: string;
  checked_at: string;
  checked_by: string | null;
  difference: string;
  rows: TieOutRow[];
}

export interface JournalRef {
  id: string;
  number: number | string;
}

export interface RunStubs {
  run: {
    id: string;
    number: string;
    status: string;
    pay_date: string;
    posted: boolean;
    journal: JournalRef | null;
  };
  batch: StubBatch | null;
  stubs: StubRow[];
  tieout: TieOut | null;
  can: { generate: boolean };
}

export interface StubDataRow {
  key: string;
  kind: string;
  code: string;
  label: string;
  current: string;
  ytd: string;
  quantity: string | null;
  rate: string | null;
}

export interface StubData {
  run: { id: string; number: string; period_start: string; period_end: string; pay_date: string };
  worker: string;
  province: string;
  employer: { name: string; address: string[] };
  employee: {
    name: string;
    address: string[];
    number: string;
    department: string;
    language: string;
  };
  sections: { key: string; title: string; rows: StubDataRow[]; current: string; ytd: string }[];
  totals: {
    gross: string;
    gross_ytd: string;
    deductions: string;
    deductions_ytd: string;
    net: string;
    net_ytd: string;
    benefits: string;
    employer_contributions: string;
    reimbursements: string;
    hours: string;
  };
  deposit: { method: string; account: string };
  vacation: {
    policy: string;
    days: string;
    hours: string;
    amount: string | null;
    accrued_amount: string | null;
  } | null;
}

export interface StubVersion {
  id: string;
  version: number;
  is_current: boolean;
  status: StubStatus;
  created_at: string;
  created_by: string | null;
  reason: string;
  net: string;
}

export interface StubDetail extends StubRow {
  data: StubData;
  run: { id: string; number: string; pay_date: string; journal: JournalRef | null };
  history: StubVersion[];
  can: { reissue: boolean };
}

export interface RegisterColumn {
  key: string;
  label: string;
}

export interface RegisterLine {
  line: number;
  run: string;
  run_number: string;
  pay_date: string;
  journal: string | null;
  journal_number: number | string | null;
}

export interface RegisterRow {
  key: string;
  label: string;
  kind: "section" | "row" | "total" | "text";
  level: number;
  values: (string | null)[];
  drill: {
    kind: "payroll_lines";
    worker: string;
    employee_number: string;
    lines: RegisterLine[];
  } | null;
}

export interface RegisterBody {
  report: string;
  params: Record<string, string | null>;
  columns: RegisterColumn[];
  rows: RegisterRow[];
  totals: RegisterRow[];
  alerts: { code: string; level: string; message: string }[];
  header: { title?: string; period_label?: string; display_name?: string };
  runs: {
    id: string;
    number: string;
    pay_date: string;
    status: string;
    journal: JournalRef | null;
    tieout: TieOut | null;
  }[];
}

export interface RegisterParams {
  run?: string;
  date_from?: string;
  date_to?: string;
  department?: string;
  group_by?: "department" | "none";
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll`;

export function registerUrl(org: string, params: RegisterParams, file?: string): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) query.set(key, value);
  if (file) query.set("file", file);
  return `${base(org)}/reports/register?${query.toString()}`;
}

export const stubApi = {
  runStubs: (org: string, run: string): Promise<ApiResult<RunStubs>> =>
    apiRequest<RunStubs>(`${base(org)}/runs/${run}/stubs`),
  generate: (org: string, run: string, retry = false): Promise<ApiResult<RunStubs>> =>
    apiRequest<RunStubs>(`${base(org)}/runs/${run}/stubs`, {
      method: "POST",
      body: retry ? { retry: true } : {},
    }),
  stub: (org: string, id: string): Promise<ApiResult<StubDetail>> =>
    apiRequest<StubDetail>(`${base(org)}/stubs/${id}`),
  pdf: (
    org: string,
    id: string,
    download = true,
  ): Promise<ApiResult<{ url: string; expires_at: string; name: string }>> =>
    apiRequest(`${base(org)}/stubs/${id}/pdf${download ? "?download=1" : ""}`),
  reissue: (org: string, id: string, reason: string): Promise<ApiResult<StubDetail>> =>
    apiRequest<StubDetail>(`${base(org)}/stubs/${id}/reissue`, {
      method: "POST",
      body: { reason },
    }),
  tieout: (org: string, run: string): Promise<ApiResult<TieOut>> =>
    apiRequest<TieOut>(`${base(org)}/runs/${run}/tieout`, { method: "POST" }),
  register: (org: string, params: RegisterParams): Promise<ApiResult<RegisterBody>> =>
    apiRequest<RegisterBody>(registerUrl(org, params)),
};

/** The run line in the wizard's hours & earnings step (focus on the employee). */
export function runLineHref(org: string, run: string, worker: string): string {
  return `/o/${org}/payroll/runs/${run}?step=2&worker=${worker}`;
}

export function journalHref(org: string, journal: string): string {
  return `/o/${org}/accounting/journals/${journal}`;
}

export function stubsHref(org: string, run: string, stub?: string): string {
  return `/o/${org}/payroll/runs/${run}/stubs${stub ? `?stub=${stub}` : ""}`;
}
