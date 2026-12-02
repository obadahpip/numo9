/**
 * Client for the inventory analytics APIs (H-09-T08), under
 * `/api/v1/o/<org>/inventory/analytics/…`: the best-sellers rankings, the lines behind one item's
 * figures, the CSV / XLSX export link, the ABC thresholds, the freshness stamp and Refresh, and an
 * item's Analytics tab. Every call resolves (never throws on an HTTP error). Amounts are decimal
 * strings in the organisation's base currency; `null` margins mean "n/a" (no cost).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export type Metric = "qty" | "revenue" | "margin" | "margin_pct";
export type Preset =
  | "this_month"
  | "last_month"
  | "this_quarter"
  | "last_quarter"
  | "ytd"
  | "last_90_days"
  | "last_12_months";
export type ItemType = "tracked" | "untracked" | "service";
export type AbcClass = "A" | "B" | "C" | "";

export const METRICS: readonly Metric[] = ["qty", "revenue", "margin", "margin_pct"];
export const PRESETS: readonly Preset[] = [
  "this_month",
  "last_month",
  "this_quarter",
  "last_quarter",
  "ytd",
  "last_90_days",
  "last_12_months",
];

export interface RankingParams {
  metric?: Metric;
  preset?: Preset;
  from?: string;
  to?: string;
  category?: string;
  location?: string;
  customer?: string;
  price_list?: string;
  item_type?: ItemType | "";
  direction?: "top" | "bottom";
  limit?: number;
}

export interface RankingRow {
  rank: number;
  previous_rank: number | null;
  /** Previous rank − rank: positive = moved up; null = new. */
  movement: number | null;
  item: { id: string | null; code: string; name: string; type: ItemType };
  qty: string;
  revenue: string;
  cogs: string | null;
  margin: string | null;
  margin_pct: string | null;
  value: string | null;
  abc: AbcClass;
}

export interface Freshness {
  as_of: string | null;
  updated_at: string | null;
  rows: number;
  duration_ms: number;
}

export interface AbcPart {
  items: number;
  revenue: string;
  share: string;
}

export interface Rankings {
  as_of: string | null;
  updated_at: string | null;
  metric: Metric;
  preset: Preset | "custom";
  period: { from: string; to: string };
  previous: { from: string; to: string };
  direction: "top" | "bottom";
  limit: number;
  totals: { items: number; qty: string; revenue: string; cogs: string };
  abc: {
    thresholds: { a: string; b: string; c: string };
    summary: Record<"A" | "B" | "C", AbcPart>;
  };
  rows: RankingRow[];
}

export interface FactLine {
  date: string;
  kind: "invoice" | "void" | "credit_note" | "cost_adjustment";
  kind_label: string;
  document_type: "sales.invoice" | "sales.credit_note";
  document_id: string;
  document_number: string;
  href: string;
  customer: { id: string; name: string };
  item: { id: string; code: string; name: string };
  location: string;
  qty: string;
  revenue: string;
  cogs: string | null;
  margin: string | null;
}

export interface FactLines {
  period: { from: string; to: string };
  count: number;
  totals: { qty: string; revenue: string };
  lines: FactLine[];
}

export interface RankInfo {
  rank: number | null;
  of: number;
  movement: number | null;
  previous_rank: number | null;
  value: string | null;
}

export interface ItemAnalytics extends Freshness {
  item: { id: string; code: string; name: string };
  period: { from: string; to: string };
  has_cost: boolean;
  abc: AbcClass;
  ranks: { revenue: RankInfo; qty: RankInfo; margin: RankInfo };
  trend: { month: string; qty: string; revenue: string; margin: string | null }[];
}

export interface RefreshResult extends Freshness {
  status: "done" | "queued";
  job: string | null;
}

export interface Refusal {
  code?: string;
  detail?: string;
  field?: string;
}

/** The query string of a ranking request (empty values left out). */
export function rankingQuery(params: RankingParams, extra: Record<string, string> = {}): string {
  const pairs: [string, string][] = [];
  for (const [key, value] of Object.entries({ ...params, ...extra })) {
    if (value === undefined || value === "" || value === null) continue;
    pairs.push([key, String(value)]);
  }
  return pairs.length ? `?${new URLSearchParams(pairs)}` : "";
}

export const analyticsApi = {
  rankings: (org: string, params: RankingParams): Promise<ApiResult<Rankings>> =>
    apiRequest<Rankings>(`${base(org)}/analytics/rankings${rankingQuery(params)}`),
  lines: (org: string, params: RankingParams, item: string): Promise<ApiResult<FactLines>> =>
    apiRequest<FactLines>(`${base(org)}/analytics/rankings/lines${rankingQuery(params, { item })}`),
  /** The download link of the lines behind the rows shown. */
  exportUrl: (org: string, params: RankingParams, type: "csv" | "xlsx"): string =>
    `${base(org)}/analytics/rankings/export${rankingQuery(params, { type })}`,
  freshness: (org: string): Promise<ApiResult<Freshness>> =>
    apiRequest<Freshness>(`${base(org)}/analytics/freshness`),
  refresh: (org: string): Promise<ApiResult<RefreshResult>> =>
    apiRequest<RefreshResult>(`${base(org)}/analytics/refresh`, { method: "POST" }),
  item: (org: string, item: string): Promise<ApiResult<ItemAnalytics>> =>
    apiRequest<ItemAnalytics>(`${base(org)}/items/${enc(item)}/analytics`),
};

/** A numeric value of the metric for the chart (n/a → 0, drawn as no bar). */
export function metricNumber(row: RankingRow): number {
  const n = Number(row.value ?? 0);
  return Number.isFinite(n) ? n : 0;
}
