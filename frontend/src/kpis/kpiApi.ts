/**
 * Client for the management KPI APIs (H-13), under `/api/v1/o/<org>/analytics/kpis`. Every call
 * resolves (never throws on an HTTP error): screens branch on `status`.
 *
 * - `cost-accounts` (H-13-T07): the fixed / variable cost-account mapping and its choices;
 * - (root), `export`, `<key>/detail`, `<key>/export`, `<key>/threshold` (H-13-T08): the KPI grid,
 *   its XLSX / PDF export, one KPI's detail and the organisation's thresholds.
 *
 * Values are decimal strings rounded to the KPI's decimals; `null` = n/a (with `reason`,
 * `message` and maybe `action`).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type CostKind = "fixed" | "variable";

export interface CostAccountRef {
  id: string;
  code: string;
  name: string;
  subtype: string;
  /** How many sub-accounts the account has (they count with it). */
  sub_accounts: number;
}

export interface CostRow {
  id: string;
  type: "account" | "group";
  account: CostAccountRef | null;
  subtype: string;
  label: string;
}

export interface CostMapping {
  fixed: CostRow[];
  variable: CostRow[];
  choices: {
    accounts: CostAccountRef[];
    groups: { subtype: string; label: string }[];
  };
  last_change: { at: string; by: string } | null;
}

/** One entry of a `PUT`: an account (public id) or an account group (expense sub-type). */
export type CostEntry = { account: string } | { subtype: string };

export interface CostRefusal {
  code?: string;
  /** `fixed.0`, `variable.2`… → the reason in words. */
  errors?: Record<string, string>;
  detail?: string;
}

export type KpiUnit = "percent" | "ratio" | "days" | "units" | "currency";
export type KpiStatus = "on_target" | "watch" | "alert";
export type Preset =
  | "this_month"
  | "last_month"
  | "this_quarter"
  | "last_quarter"
  | "ytd"
  | "last_90_days"
  | "last_12_months";
export type CompareMode = "previous" | "prior_year" | "none";

export const PRESETS: readonly Preset[] = [
  "this_month",
  "last_month",
  "this_quarter",
  "last_quarter",
  "ytd",
  "last_90_days",
  "last_12_months",
];
export const COMPARES: readonly CompareMode[] = ["previous", "prior_year", "none"];

export interface KpiInput {
  name: string;
  source: string | null;
  label: string;
  unit: string;
  value: string | null;
  href: string | null;
}

export interface KpiFormula {
  id: string;
  key: string;
  version: number;
  scope: string;
  is_default: boolean;
  expression: string;
  name: string;
  source_note: string;
  output_unit: string;
}

export interface KpiRow {
  key: string;
  name: string;
  description: string;
  section: string;
  unit: KpiUnit;
  decimals: number;
  direction: "higher_better" | "lower_better";
  value: string | null;
  reason: string | null;
  message: string;
  action: string | null;
  compare: {
    value: string | null;
    reason: string | null;
    message: string;
    action: string | null;
  } | null;
  change: string | null;
  status: KpiStatus | null;
  status_label: string;
  threshold: { id: string; target: string; alert: string } | null;
  formula: KpiFormula | null;
  default_formula: boolean;
  inputs: KpiInput[];
  trend: { from: string; to: string; value: string | null }[];
  /** Detail only: the inputs in the compare period. */
  compare_inputs?: KpiInput[];
}

export interface KpiGroupInfo {
  code: string;
  label: string;
  sections: { code: string; label: string }[];
}

export interface KpiGrid {
  group: KpiGroupInfo;
  groups: KpiGroupInfo[];
  period: { from: string; to: string; preset: string };
  compare: { from: string; to: string; mode: CompareMode } | null;
  computed_at: string;
  can_manage: boolean;
  kpis: KpiRow[];
}

export interface KpiParams {
  group?: string;
  preset?: Preset;
  from?: string;
  to?: string;
  compare?: CompareMode;
  trend?: number;
}

export interface KpiRefusal {
  code?: string;
  field?: string;
  detail?: string;
}

export function kpiQuery(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams();
  const order = ["group", "preset", "from", "to", "compare", "trend", "type"];
  const names = [...order, ...Object.keys(params).filter((n) => !order.includes(n))];
  for (const name of names) {
    const value = params[name];
    if (value !== undefined && value !== "") q.set(name, String(value));
  }
  const text = q.toString();
  return text ? `?${text}` : "";
}

export const kpisBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/analytics/kpis`;

export const kpiApi = {
  grid: (org: string, params: KpiParams): Promise<ApiResult<KpiGrid>> =>
    apiRequest<KpiGrid>(`${kpisBase(org)}${kpiQuery({ ...params })}`),
  detail: (org: string, key: string, params: KpiParams): Promise<ApiResult<KpiGrid>> =>
    apiRequest<KpiGrid>(
      `${kpisBase(org)}/${encodeURIComponent(key)}/detail${kpiQuery({ ...params, trend: undefined })}`,
    ),
  exportUrl: (org: string, type: "pdf" | "xlsx", params: KpiParams): string =>
    `${kpisBase(org)}/export${kpiQuery({ ...params, trend: undefined, type })}`,
  detailExportUrl: (org: string, key: string, params: KpiParams): string =>
    `${kpisBase(org)}/${encodeURIComponent(key)}/export${kpiQuery({ ...params, trend: undefined })}`,
  setThreshold: (
    org: string,
    key: string,
    body: { target: string; alert: string },
  ): Promise<ApiResult<{ id: string; target: string; alert: string }>> =>
    apiRequest(`${kpisBase(org)}/${encodeURIComponent(key)}/threshold`, { method: "PUT", body }),
  removeThreshold: (org: string, key: string): Promise<ApiResult<null>> =>
    apiRequest(`${kpisBase(org)}/${encodeURIComponent(key)}/threshold`, { method: "DELETE" }),
  costAccounts: (org: string): Promise<ApiResult<CostMapping>> =>
    apiRequest<CostMapping>(`${kpisBase(org)}/cost-accounts`),
  saveCostAccounts: (
    org: string,
    body: Record<CostKind, CostEntry[]>,
  ): Promise<ApiResult<CostMapping>> =>
    apiRequest<CostMapping>(`${kpisBase(org)}/cost-accounts`, { method: "PUT", body }),
};
