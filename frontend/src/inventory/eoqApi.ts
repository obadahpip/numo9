/**
 * Client for the EOQ APIs (H-11-T11), under `/api/v1/o/<org>/inventory/…`: the EOQ parameters
 * grid (bulk edit, derive from history), the engine's suggestion for one item and the EOQ
 * settings. Every call resolves (never throws on an HTTP error). Figures are decimal strings;
 * `null` = not set (the organisation default applies, or no value).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { ItemRef, LocationRef } from "./reorderApi";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export type DemandSource = "manual" | "derived";
export type HoldingMode = "amount" | "percent";

/** The editable values of a row (the grid's columns). */
export interface EoqValues {
  annual_demand: string | null;
  demand_sigma: string | null;
  ordering_cost: string | null;
  holding_mode: HoldingMode;
  holding_cost: string | null;
  service_level: string | null;
  safety_stock: string | null;
  lead_time_days: number | null;
}

export interface EoqParamsRow extends EoqValues {
  /** `null`: no row yet — the organisation defaults apply. */
  id: string | null;
  item: ItemRef;
  /** `null`: every location. */
  location: LocationRef | null;
  demand_source: DemandSource;
  derived_at: string | null;
  derivation: Record<string, unknown>;
  supplier_lead_time: number | null;
}

export interface EoqSettings {
  default_lead_time_days: number;
  default_service_level: string;
  default_ordering_cost: string | null;
  default_holding_pct: string;
  derive_window: number;
  auto_draft: boolean;
  digest_enabled: boolean;
}

export interface EoqGrid {
  count: number;
  results: EoqParamsRow[];
  settings: EoqSettings;
}

export interface RowInput extends Partial<EoqValues> {
  item: string;
  location: string | null;
  demand_source?: DemandSource;
  remove?: boolean;
}

export interface RowError {
  row: number;
  field: string;
  code: string;
  detail: string;
}

export interface EoqRefusal {
  code?: string;
  detail?: string;
  errors?: RowError[];
  [field: string]: unknown;
}

/** A formula version as stored with a figure (`version_ref`). */
export interface FormulaVersionRef {
  id: string;
  key: string;
  version: number;
  name: string;
  scope: "platform" | "practice" | "organisation";
  owner: string | null;
  is_default: boolean;
  approved_at: string | null;
}

export interface ExplainedFormula extends FormulaVersionRef {
  expression: string;
  unit: string;
  inputs: { name: string; label: string; unit: string; value: string }[];
  result: string;
}

/** The engine's explanation (`EoqResult.explanation()`). */
export interface EoqExplanation {
  status: string;
  message: string;
  eoq: string | null;
  safety_stock: string | null;
  reorder_point: string | null;
  qty: string | null;
  moq: string | null;
  inputs: Record<string, string | null>;
  notes: { code: string; text: string }[];
  formulas: ExplainedFormula[];
}

export interface EoqSuggestion extends EoqExplanation {
  item: ItemRef;
  location: LocationRef | null;
  versions: Record<string, FormulaVersionRef>;
}

export const eoqApi = {
  grid: (
    org: string,
    params: { q?: string; limit?: number; offset?: number } = {},
  ): Promise<ApiResult<EoqGrid>> => {
    const pairs = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
    const q = pairs.length ? `?${new URLSearchParams(pairs.map(([k, v]) => [k, String(v)]))}` : "";
    return apiRequest<EoqGrid>(`${inv(org)}/eoq-parameters${q}`);
  },
  save: (
    org: string,
    rows: RowInput[],
  ): Promise<ApiResult<{ results: EoqParamsRow[] } & EoqRefusal>> =>
    apiRequest(`${inv(org)}/eoq-parameters`, { method: "PUT", body: { rows } }),
  derive: (
    org: string,
    items: string[],
    location: string | null = null,
  ): Promise<ApiResult<{ count: number; results: EoqParamsRow[] } & EoqRefusal>> =>
    apiRequest(`${inv(org)}/eoq-parameters/derive`, { method: "POST", body: { items, location } }),
  suggest: (org: string, item: string, location?: string): Promise<ApiResult<EoqSuggestion>> =>
    apiRequest<EoqSuggestion>(
      `${inv(org)}/eoq/suggest?item=${enc(item)}${location ? `&location=${enc(location)}` : ""}`,
    ),
  settings: (org: string): Promise<ApiResult<EoqSettings>> =>
    apiRequest<EoqSettings>(`${inv(org)}/eoq-settings`),
  saveSettings: (org: string, body: EoqSettings): Promise<ApiResult<EoqSettings & EoqRefusal>> =>
    apiRequest(`${inv(org)}/eoq-settings`, { method: "PUT", body }),
};

/** "Using EOQ formula v2 — Profitex, approved 12 Nov 2026": the banner's parts. */
export function bannerParts(ref: FormulaVersionRef | undefined): {
  version: number;
  owner: string;
  date: string;
  isDefault: boolean;
} | null {
  if (!ref) return null;
  return {
    version: ref.version,
    owner: ref.owner ?? "",
    date: ref.approved_at ? ref.approved_at.slice(0, 10) : "",
    isDefault: ref.is_default,
  };
}
