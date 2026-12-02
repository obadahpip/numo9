/**
 * Client for the budgets API (K-04-T05), under `/api/v1/o/<org>/budgets…`. Every call resolves
 * (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type BudgetStatus = "draft" | "approved" | "archived";
export type BudgetVersion = "original" | "revised";
export type BudgetBook = "accounting" | "tax";
export type FillHelper = "copy_actuals" | "percent" | "spread_even" | "spread_seasonal";

export const FILL_HELPERS: readonly FillHelper[] = [
  "copy_actuals",
  "percent",
  "spread_even",
  "spread_seasonal",
];

export interface Budget {
  id: string;
  name: string;
  fiscal_year: number;
  version: BudgetVersion;
  version_label: string;
  book: BudgetBook;
  book_label: string;
  status: BudgetStatus;
  status_label: string;
  editable: boolean;
  start_date: string;
  end_date: string;
  /** First day of each month of the budget's fiscal year (`2026-01-01`…). */
  months: string[];
  notes: string;
  total: string;
  url: string;
  updated_at: string;
}

export interface GridAccount {
  id: string;
  code: string;
  name: string;
  type: "revenue" | "expense";
}

export interface GridProject {
  id: string;
  code: string;
  name: string;
}

export interface GridRow {
  account: GridAccount;
  project: GridProject | null;
  /** One 2-decimal string per month. */
  amounts: string[];
  total: string;
}

export interface Grid {
  budget: Budget;
  months: string[];
  rows: GridRow[];
  totals: {
    revenue: string[];
    expenses: string[];
    net: string[];
    revenue_total: string;
    expenses_total: string;
    net_total: string;
  };
}

/** A grid row as sent: the account and project by code (or id), amounts as typed. */
export interface GridRowInput {
  account: string;
  project?: string | null;
  amounts: (string | null)[];
}

export interface GridProblem {
  row: number;
  field: string;
  code: string;
  message: string;
}

export interface FillAnswer {
  helper: FillHelper;
  rows: { account: string; project: string | null; amounts: string[]; total: string }[];
}

export interface ImportAnswer {
  rows: number;
  lines: number;
  total: string;
  problems: GridProblem[];
  written: boolean;
}

export interface BudgetLines {
  budget: { id: string; name: string };
  account: { id: string; code: string; name: string };
  total: string;
  count: number;
  lines: { month: string; project: { code: string; name: string } | null; amount: string }[];
  grid_url: string;
}

export interface BudgetInput {
  name?: string;
  fiscal_year?: number;
  version?: BudgetVersion;
  book?: BudgetBook;
  status?: BudgetStatus;
  notes?: string;
  copy_from?: string | null;
}

/** A refusal: `{field: [messages]}` or `{code, detail, problems?}`. */
export interface Refusal {
  code?: string;
  detail?: string;
  problems?: GridProblem[];
  [field: string]: unknown;
}

/** The first readable message of a refusal. */
export function refusalMessage(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const refusal = body as Refusal;
  if (typeof refusal.detail === "string") return refusal.detail;
  for (const value of Object.values(refusal)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/budgets`;

function query(params: Record<string, string | undefined | null>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const budgetsApi = {
  list: (
    org: string,
    filters: { status?: string; fiscal_year?: string } = {},
  ): Promise<ApiResult<{ results: Budget[]; count: number }>> =>
    apiRequest(`${base(org)}${query(filters)}`),
  create: (org: string, body: BudgetInput): Promise<ApiResult<Budget & Refusal>> =>
    apiRequest(base(org), { method: "POST", body }),
  get: (org: string, id: string): Promise<ApiResult<Budget>> =>
    apiRequest(`${base(org)}/${enc(id)}`),
  update: (org: string, id: string, body: BudgetInput): Promise<ApiResult<Budget & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "DELETE" }),
  grid: (org: string, id: string): Promise<ApiResult<Grid>> =>
    apiRequest(`${base(org)}/${enc(id)}/grid`),
  saveGrid: (org: string, id: string, rows: GridRowInput[]): Promise<ApiResult<Grid & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/grid`, { method: "PUT", body: { rows } }),
  fill: (
    org: string,
    id: string,
    body: { helper: FillHelper; rows: GridRowInput[]; percent?: string; total?: string },
  ): Promise<ApiResult<FillAnswer & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/fill`, { method: "POST", body }),
  importFile: (
    org: string,
    id: string,
    file: File,
    apply: boolean,
  ): Promise<ApiResult<ImportAnswer & Refusal>> => {
    const form = new FormData();
    form.append("file", file);
    if (apply) form.append("apply", "1");
    return apiRequest(`${base(org)}/${enc(id)}/import`, { method: "POST", body: form });
  },
  exportUrl: (org: string, id: string): string => `${base(org)}/${enc(id)}/export`,
  lines: (
    org: string,
    id: string,
    params: { account: string; from?: string; to?: string; project?: string },
  ): Promise<ApiResult<BudgetLines & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/lines${query(params)}`),
};
