/**
 * Client for the depreciation-run API (I-02-T11), under `/api/v1/o/<org>/assets/`. Every call
 * resolves (never throws on an HTTP error). Shapes mirror `backend/numo9/assets/runs_api.py` and
 * `continuity.py`; amounts are strings with two decimals.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RunStatus = "posted" | "rolled_back" | "preview";

export interface JournalRef {
  id: string;
  number: string;
  date: string;
}

export interface Run {
  id: string;
  period_end: string;
  period_start: string | null;
  status: RunStatus;
  status_label: string;
  source: "manual" | "scheduler";
  journal: JournalRef | null;
  reversal_journal: JournalRef | null;
  total: string;
  asset_count: number;
  posted_at: string | null;
  posted_by: { name: string } | null;
  rolled_back_at: string | null;
  rolled_back_by: { name: string } | null;
  rollback_reason: string;
  can_roll_back: boolean;
}

export interface RunList {
  results: Run[];
  last_run: Run | null;
  default_period_end: string;
  auto_run: boolean;
}

export interface AccountRef {
  code: string;
  name: string;
}

export interface TypeTotal {
  asset_type_id: string;
  asset_type: string;
  expense_account: AccountRef;
  accum_account: AccountRef;
  assets: number;
  amount: string;
  opening_accumulated: string;
  closing_accumulated: string;
  closing_nbv: string;
}

export interface PreviewLine {
  asset_id: string;
  number: string;
  name: string;
  asset_type_id: string;
  method: "sl" | "db";
  period_start: string;
  period_end: string;
  months: number;
  opening_accumulated: string;
  amount: string;
  closing_accumulated: string;
  closing_nbv: string;
  catch_up: boolean;
}

export interface RunPreview {
  period_end: string;
  period_start: string | null;
  total: string;
  asset_count: number;
  catch_up_count: number;
  last_run: Run | null;
  by_type: TypeTotal[];
  lines: PreviewLine[];
  skipped: { number: string; missing: string[] }[];
}

export interface Roll {
  opening_cost: string;
  additions: string;
  cost_disposals: string;
  closing_cost: string;
  opening_accum: string;
  charge: string;
  accum_disposals: string;
  closing_accum: string;
  nbv: string;
}

export interface ContinuityAsset extends Roll {
  id: string;
  number: string;
  name: string;
}

export interface ContinuityRow extends Roll {
  asset_type_id: string;
  asset_type: string;
  cost_account: string;
  accum_account: string;
  count: number;
  gl_cost: string;
  gl_accum: string;
  shared: boolean;
  assets: ContinuityAsset[];
}

export interface Continuity {
  date_from: string;
  date_to: string;
  rows: ContinuityRow[];
  totals: Roll;
  gl_cost: string;
  gl_accum: string;
  ties: boolean;
}

/** A refusal: 409 `{code, detail}` or 400 `{field: [message]}`. */
export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
const assets = (org: string) => `/api/v1/o/${enc(org)}/assets`;
const runs = (org: string) => `${assets(org)}/depreciation-runs`;

export const depreciationApi = {
  list: (org: string): Promise<ApiResult<RunList & Refusal>> => apiRequest(runs(org)),
  preview: (org: string, periodEnd: string): Promise<ApiResult<RunPreview & Refusal>> =>
    apiRequest(`${runs(org)}/preview`, { method: "POST", body: { period_end: periodEnd } }),
  post: (org: string, periodEnd: string): Promise<ApiResult<Run & Refusal>> =>
    apiRequest(`${runs(org)}/post`, { method: "POST", body: { period_end: periodEnd } }),
  rollback: (org: string, id: string, reason: string): Promise<ApiResult<Run & Refusal>> =>
    apiRequest(`${runs(org)}/${enc(id)}/rollback`, { method: "POST", body: { reason } }),
  setAutoRun: (
    org: string,
    autoRun: boolean,
  ): Promise<ApiResult<{ auto_run: boolean } & Refusal>> =>
    apiRequest(`${runs(org)}/settings`, { method: "PATCH", body: { auto_run: autoRun } }),
  continuity: (
    org: string,
    from?: string,
    to?: string,
  ): Promise<ApiResult<Continuity & Refusal>> => {
    const search = new URLSearchParams();
    if (from) search.set("from", from);
    if (to) search.set("to", to);
    const query = search.toString();
    return apiRequest(`${assets(org)}/continuity${query ? `?${query}` : ""}`);
  },
};

/** The first message of a refusal: the 409 detail, else the first field error. */
export function refusalMessage(body: Refusal | undefined): string | null {
  if (!body || typeof body !== "object") return null;
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}

export const depreciationRunsUrl = (org: string) =>
  `/o/${org}/accounting/fixed-assets/depreciation-runs`;
export const continuityUrl = (org: string) => `/o/${org}/accounting/fixed-assets/continuity`;
export const journalUrl = (org: string, id: string) => `/o/${org}/accounting/journals/${id}`;
