/**
 * Client for the stock-movement analysis APIs (H-10-T07), under
 * `/api/v1/o/<org>/inventory/analytics/movement…`: the movement & cover table, its CSV / XLSX
 * export link, the write-down drafts, the markdown seam, and the analytics settings (ABC and
 * movement thresholds). Every call resolves (never throws on an HTTP error). Quantities and
 * figures are decimal strings; `null` means "not defined" (cover: no recent sales).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/inventory/analytics`;

export type MovementClass = "fast" | "normal" | "slow" | "dead";
export type MovementReason = "fast.cover" | "normal" | "slow.cover" | "slow.no_sales" | "dead.idle";
export type Window = 30 | 90 | 180 | 365;
export type MovementSort =
  | "item"
  | "location"
  | "on_hand"
  | "value"
  | "velocity"
  | "sigma"
  | "cover"
  | "last_sale"
  | "last_receipt"
  | "sell_through"
  | "turnover"
  | "dio"
  | "class";

export const WINDOWS: readonly Window[] = [30, 90, 180, 365];
export const CLASSES: readonly MovementClass[] = ["fast", "normal", "slow", "dead"];

export interface MovementParams {
  window?: Window;
  as_at?: string;
  exclude_stockouts?: boolean;
  location?: string;
  class?: MovementClass;
  insufficient?: boolean;
  q?: string;
  sort?: MovementSort;
  direction?: "asc" | "desc";
  limit?: number;
  offset?: number;
}

export interface Ref {
  id: string;
  code: string;
  name: string;
}

export interface MovementRow {
  item: Ref;
  location: Ref;
  on_hand: string;
  on_hand_value: string;
  back_order: boolean;
  sold: string;
  velocity: string;
  sigma: string;
  days: number;
  history_days: number;
  stockout_days: number;
  insufficient_history: boolean;
  /** Days of cover; null = no recent sales while stock is on hand (cover ∞). */
  cover_days: string | null;
  last_sale: string | null;
  last_receipt: string | null;
  idle_days: number | null;
  opening: string;
  received: string;
  sell_through: string | null;
  cogs: string;
  average_value: string;
  turnover: string | null;
  dio: string | null;
  class: MovementClass;
  reason: MovementReason;
}

export interface Thresholds {
  dead_days: number;
  slow_cover_days: number;
  fast_cover_days: number;
}

export interface Movement {
  as_at: string;
  window: Window;
  exclude_stockouts: boolean;
  period: { from: string; to: string };
  snapshot: { first_date: string | null; last_date: string | null; built_at: string | null };
  thresholds: Thresholds;
  counts: Record<MovementClass | "all" | "insufficient_history", number>;
  total: number;
  sort: MovementSort;
  direction: "asc" | "desc";
  limit: number;
  offset: number;
  markdown_available: boolean;
  rows: MovementRow[];
}

export interface ActionItem {
  item: string;
  location: string;
  qty?: string;
}

export interface WriteDowns {
  drafts: {
    id: string;
    status: string;
    href: string;
    location: Ref;
    estimated_value: string;
    lines: { item: Ref; qty: string; estimated_value: string }[];
  }[];
  skipped: number;
}

export interface AnalyticsSettings extends Thresholds {
  /** The settings row (its audit history); null until the first change. */
  id: string | null;
  abc_a: string;
  abc_b: string;
  abc_c: string;
  window: Window;
  exclude_stockouts: boolean;
}

export interface Refusal {
  code?: string;
  detail?: string;
  field?: string;
}

/** The query string of a movement request (empty values left out). */
export function movementQuery(params: MovementParams, extra: Record<string, string> = {}): string {
  const pairs: [string, string][] = [];
  for (const [key, value] of Object.entries({ ...params, ...extra })) {
    if (value === undefined || value === "" || value === null) continue;
    pairs.push([key, String(value)]);
  }
  return pairs.length ? `?${new URLSearchParams(pairs)}` : "";
}

export const movementApi = {
  movement: (org: string, params: MovementParams): Promise<ApiResult<Movement>> =>
    apiRequest<Movement>(`${base(org)}/movement${movementQuery(params)}`),
  /** The download link of every row matching the parameters (no paging). */
  exportUrl: (org: string, params: MovementParams, type: "csv" | "xlsx"): string => {
    const rest = { ...params };
    delete rest.limit;
    delete rest.offset;
    return `${base(org)}/movement/export${movementQuery(rest, { type })}`;
  },
  writeDowns: (
    org: string,
    body: { items: ActionItem[]; date?: string; reference?: string },
  ): Promise<ApiResult<WriteDowns | Refusal>> =>
    apiRequest<WriteDowns | Refusal>(`${base(org)}/movement/write-downs`, {
      method: "POST",
      body,
    }),
  markdown: (
    org: string,
    items: ActionItem[],
  ): Promise<ApiResult<{ id: string; href: string } | Refusal>> =>
    apiRequest<{ id: string; href: string } | Refusal>(`${base(org)}/movement/markdown`, {
      method: "POST",
      body: { items },
    }),
  settings: (org: string): Promise<ApiResult<AnalyticsSettings>> =>
    apiRequest<AnalyticsSettings>(`${base(org)}/settings`),
  saveSettings: (
    org: string,
    body: Partial<Omit<AnalyticsSettings, "abc_c" | "id">>,
  ): Promise<ApiResult<AnalyticsSettings | Refusal>> =>
    apiRequest<AnalyticsSettings | Refusal>(`${base(org)}/settings`, { method: "PUT", body }),
};

export type CoverTone = "success" | "warning" | "danger" | "neutral";
export type CoverKind = "days" | "none" | "out" | "backorder";

/** The traffic light of a row's cover (wireframe H-10.1): green up to the Fast threshold, amber
 * up to Slow, red above Slow or without recent sales; neutral for out of stock / back-order. */
export function coverOf(
  row: Pick<MovementRow, "cover_days" | "on_hand" | "back_order">,
  thresholds: Thresholds,
): { kind: CoverKind; tone: CoverTone } {
  if (row.back_order) return { kind: "backorder", tone: "neutral" };
  if (Number(row.on_hand) <= 0) return { kind: "out", tone: "neutral" };
  if (row.cover_days === null) return { kind: "none", tone: "danger" };
  const days = Number(row.cover_days);
  if (days > thresholds.slow_cover_days) return { kind: "days", tone: "danger" };
  if (days <= thresholds.fast_cover_days) return { kind: "days", tone: "success" };
  return { kind: "days", tone: "warning" };
}
