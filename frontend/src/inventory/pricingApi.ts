/**
 * Client for the margins & price scenario APIs (H-12-T10), under `/api/v1/o/<org>/inventory/`:
 * the margins pivot (`analytics/margins`), price scenarios (CRUD, project, compare, apply), the
 * variable cost rules and the pricing settings. Every call resolves (never throws on an HTTP
 * error). Money and quantities are decimal strings; `null` means "not defined" (a percentage
 * without revenue, a per-unit figure without units, COGS of an item that carries no cost).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export type MarginGroup = "sku" | "category" | "location" | "customer";
export const GROUPS: readonly MarginGroup[] = ["sku", "category", "location", "customer"];
export type CostKind = "freight_out" | "commission" | "payment_processing" | "packaging" | "other";
export const COST_KINDS: readonly CostKind[] = [
  "freight_out",
  "commission",
  "payment_processing",
  "packaging",
  "other",
];
export const PRESETS = [
  "this_month",
  "last_month",
  "this_quarter",
  "last_quarter",
  "ytd",
  "last_90_days",
  "last_12_months",
] as const;
export type Preset = (typeof PRESETS)[number];

export interface MarginParams {
  preset?: Preset;
  from?: string;
  to?: string;
  group?: MarginGroup;
  category?: string;
  location?: string;
  customer?: string;
}

export interface MarginRow {
  key: string | null;
  code: string;
  name: string;
  costed: boolean;
  units: string;
  revenue: string;
  cogs: string | null;
  gross_profit: string;
  gm_pct: string | null;
  variable_costs: string;
  costs: Partial<Record<CostKind, string>>;
  cm: string;
  cm_pct: string | null;
  price_per_unit: string | null;
  gp_per_unit: string | null;
  cm_per_unit: string | null;
}

export type WaterfallStep = "revenue" | "cogs" | "gross_profit" | CostKind | "contribution_margin";

export interface FormulaRef {
  id: string;
  key: string;
  version: number;
  scope: string;
  is_default: boolean;
}

export interface Margins {
  period: { from: string; to: string; preset: string };
  group: MarginGroup;
  rows: MarginRow[];
  totals: MarginRow;
  waterfall: { step: WaterfallStep; kind: "total" | "cost"; amount: string }[];
  formulas: Record<string, FormulaRef>;
  freshness?: { built_at?: string | null };
}

export type ChangeType = "pct" | "amount" | "target_margin" | "target_price";
export const CHANGE_TYPES: readonly ChangeType[] = [
  "pct",
  "amount",
  "target_margin",
  "target_price",
];
export type Rounding = "none" | "99" | "95" | "05" | "whole";
export const ROUNDINGS: readonly Rounding[] = ["none", "99", "95", "05", "whole"];
export type ScenarioStatus = "draft" | "applied" | "discarded";

export interface ScenarioWarning {
  code: string;
  severity: "warning" | "info";
  params: Record<string, string>;
  message: string;
}

export interface Figures {
  units: string;
  revenue: string;
  cogs: string;
  variable_costs: string;
  cm: string;
}

export interface ScenarioLine {
  item: { id: string; code: string; name: string; status: string };
  current_price: string | null;
  change_type: ChangeType;
  change_value: string;
  elasticity: string;
  rounding: Rounding;
  expected_units: string | null;
  unit_cost: string | null;
  baseline: Figures;
  projected: Figures & { price: string | null };
  delta_price: string | null;
  delta_cm: string;
  warnings: ScenarioWarning[];
}

export interface ScenarioTotals {
  baseline?: Figures;
  projected?: Figures;
  delta_cm?: string;
  delta_cm_pct?: string | null;
  lines?: number;
  warnings?: number;
}

export interface ScenarioSummary {
  id: string;
  name: string;
  status: ScenarioStatus;
  source: "manual" | "markdown";
  baseline: { from: string; to: string };
  price_list: { id: string; name: string; currency: string } | null;
  currency: string;
  notes: string;
  projected_on: string | null;
  totals: ScenarioTotals;
  applied: {
    price_list: { id: string; name: string };
    from: string | null;
    at: string | null;
  } | null;
  created_at: string;
  estimate: boolean;
}

export interface Scenario extends ScenarioSummary {
  lines: ScenarioLine[];
  disclaimer: string;
}

export interface Comparison {
  scenarios: ScenarioSummary[];
  best: string | null;
  disclaimer: string;
}

export interface LineChange {
  item: string;
  change_type?: ChangeType;
  change_value?: string;
  elasticity?: string;
  rounding?: Rounding;
  expected_units?: string | null;
}

export interface ScenarioPatch {
  name?: string;
  notes?: string;
  baseline_from?: string;
  baseline_to?: string;
  price_list?: string;
  lines?: LineChange[];
  set?: Omit<LineChange, "item" | "expected_units"> & { items?: string[] };
  add_items?: string[];
  remove_items?: string[];
}

export interface ScenarioCreate {
  name: string;
  items?: string[];
  category?: string;
  baseline_from?: string;
  baseline_to?: string;
  price_list?: string;
  change_type?: ChangeType;
  change_value?: string;
  elasticity?: string;
  rounding?: Rounding;
}

export type ApplyOutcome = "will_change" | "will_add" | "changed" | "new" | "skipped" | "failed";

export interface ApplyRow {
  item: { id: string; code: string; name: string };
  outcome: ApplyOutcome;
  old_price: string | null;
  new_price: string | null;
  from: string;
  old_ends: string | null;
  until: string | null;
  reason: string;
  warnings: string[];
}

export interface ApplyResult {
  applied: boolean;
  counts: { changed: number; new: number; skipped: number; failed: number };
  rows: ApplyRow[];
  /** A large scenario applies as a background job (H-12-T15). */
  job?: {
    id: string;
    status: string;
    done: boolean;
    progress: { done: number; total: number | null };
    error?: string;
  };
  audit_batch?: string | null;
}

export interface Refusal {
  code?: string;
  detail?: string;
  field?: string;
}

export interface PriceListOption {
  id: string;
  name: string;
  currency: string;
  is_default?: boolean;
}

function query(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const pricingApi = {
  margins: (org: string, params: MarginParams): Promise<ApiResult<Margins | Refusal>> =>
    apiRequest<Margins | Refusal>(`${base(org)}/analytics/margins${query(params)}`),
  scenarios: (
    org: string,
    params: { status?: ScenarioStatus; q?: string } = {},
  ): Promise<ApiResult<{ results: ScenarioSummary[] }>> =>
    apiRequest<{ results: ScenarioSummary[] }>(`${base(org)}/price-scenarios${query(params)}`),
  create: (org: string, body: ScenarioCreate): Promise<ApiResult<Scenario | Refusal>> =>
    apiRequest<Scenario | Refusal>(`${base(org)}/price-scenarios`, { method: "POST", body }),
  scenario: (org: string, id: string): Promise<ApiResult<Scenario>> =>
    apiRequest<Scenario>(`${base(org)}/price-scenarios/${enc(id)}`),
  update: (org: string, id: string, body: ScenarioPatch): Promise<ApiResult<Scenario | Refusal>> =>
    apiRequest<Scenario | Refusal>(`${base(org)}/price-scenarios/${enc(id)}`, {
      method: "PATCH",
      body,
    }),
  project: (org: string, id: string): Promise<ApiResult<Scenario | Refusal>> =>
    apiRequest<Scenario | Refusal>(`${base(org)}/price-scenarios/${enc(id)}/project`, {
      method: "POST",
    }),
  discard: (org: string, id: string): Promise<ApiResult<ScenarioSummary | Refusal>> =>
    apiRequest<ScenarioSummary | Refusal>(`${base(org)}/price-scenarios/${enc(id)}`, {
      method: "DELETE",
    }),
  compare: (org: string, ids: string[]): Promise<ApiResult<Comparison | Refusal>> =>
    apiRequest<Comparison | Refusal>(
      `${base(org)}/price-scenarios/compare${query({ ids: ids.join(",") })}`,
    ),
  apply: (
    org: string,
    id: string,
    body: { price_list: string; effective_from: string; preview: boolean },
  ): Promise<ApiResult<ApplyResult | Refusal>> =>
    apiRequest<ApplyResult | Refusal>(`${base(org)}/price-scenarios/${enc(id)}/apply`, {
      method: "POST",
      body,
    }),
  applyJob: (org: string, id: string, job: string): Promise<ApiResult<ApplyResult | Refusal>> =>
    apiRequest<ApplyResult | Refusal>(`${base(org)}/price-scenarios/${enc(id)}/apply/${enc(job)}`),
  priceLists: (org: string): Promise<ApiResult<{ results: PriceListOption[] }>> =>
    apiRequest<{ results: PriceListOption[] }>(`${base(org)}/price-lists`),
};

/** A signed decimal string: "+12.50", "-3.00", "0.00" — the sign is always written. */
export function signed(value: string | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return value;
  if (n > 0) return `+${value.replace(/^\+/, "")}`;
  if (n === 0) return value.replace(/^-/, "");
  return value.startsWith("-") ? `−${value.slice(1)}` : value;
}

/** The tone of a delta: up is good for revenue and margin, a fall is bad; 0 is neutral. */
export function deltaTone(value: string | null | undefined): "success" | "danger" | "neutral" {
  const n = Number(value ?? 0);
  if (!Number.isFinite(n) || n === 0) return "neutral";
  return n > 0 ? "success" : "danger";
}

/** Difference of two decimal strings to the cent ("" when either is missing). */
export function diff(after: string | null | undefined, before: string | null | undefined): string {
  if (after === null || after === undefined || before === null || before === undefined) return "";
  return (Number(after) - Number(before)).toFixed(2);
}

/** Percentage change of `after` over `before`, one decimal ("" without a base). */
export function pctChange(after: string | undefined, before: string | undefined): string {
  const b = Number(before ?? 0);
  if (!b) return "";
  return (((Number(after ?? 0) - b) / Math.abs(b)) * 100).toFixed(1);
}
