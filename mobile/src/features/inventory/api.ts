// Y-02-T40, Y-02-T41: inventory insights [v2.1] — the H-09 best-seller ranking and the H-07 / H-11
// reorder suggestions with their EOQ quantities, and the H-07-T05 "create PO drafts" action. The
// ranking, margins, EOQ and suggested quantities are the server's; the app only shows them.
//   GET  /o/{org}/inventory/analytics/rankings?metric=&preset=&limit=&trend=1
//   GET  /o/{org}/inventory/reorder/suggestions
//   POST /o/{org}/inventory/reorder/purchase-orders {lines: [{rule, qty?, supplier?}]}
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { unwrap, type Schema } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

export const METRICS = ["qty", "revenue", "margin"] as const;
export type Metric = (typeof METRICS)[number];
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
export const RANKING_LIMIT = 10;

export interface TrendPoint {
  month: string;
  qty: string;
  revenue: string;
  margin: string | null;
}

export interface RankingRow {
  rank: number;
  previous_rank: number | null;
  movement: number | null;
  item: { id: string | null; code: string; name: string; type: string };
  qty: string;
  revenue: string;
  cogs: string | null;
  margin: string | null;
  margin_pct: string | null;
  value: string | null;
  abc: string;
  trend?: TrendPoint[];
}

export interface Rankings {
  metric: Metric;
  preset: string;
  period: { from: string; to: string };
  as_of: string | null;
  totals: { items: number; qty: string; revenue: string; cogs: string };
  rows: RankingRow[];
}

export interface Suggestion {
  rule: string;
  item: { id: string; code: string; name: string; unit?: string | null };
  location: { id: string; name: string } | null;
  on_hand: string;
  available: string;
  on_order: string;
  reorder_point: string;
  reorder_qty: string;
  max_level: string | null;
  eoq: string | null;
  eoq_status: string;
  eoq_message: string;
  moq: string | null;
  qty: string;
  below: boolean;
  covered: boolean;
  supplier: { id: string; name: string } | null;
  unit_cost: string | null;
  amount: string;
}

export interface SuggestionGroup {
  supplier: { id: string; name: string } | null;
  total: string;
  rows: Suggestion[];
}

export interface Suggestions {
  count: number;
  groups: SuggestionGroup[];
}

export interface DraftOrder {
  id: string;
  status: string;
  supplier: { id: string; name: string } | null;
  lines: number;
  total: string;
  url: string;
}

export const rankingsKey = (org: string, metric: Metric, preset: Preset) =>
  orgKey(org, "inventory", "rankings", metric, preset);
export const suggestionsKey = (org: string) => orgKey(org, "inventory", "reorder", "suggestions");

export function useRankings(org: string | null, metric: Metric, preset: Preset, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? rankingsKey(org, metric, preset) : userKey("inventory", "rankings", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/inventory/analytics/rankings", {
          params: {
            path: { org: org as string },
            query: { metric, preset, limit: RANKING_LIMIT, trend: true },
          },
        }),
      )) as unknown as Rankings,
    enabled: Boolean(org) && enabled,
    staleTime: STALE_TIMES.list,
  });
}

export function useSuggestions(org: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? suggestionsKey(org) : userKey("inventory", "suggestions", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/inventory/reorder/suggestions", {
          params: { path: { org: org as string } },
        }),
      )) as unknown as Suggestions,
    enabled: Boolean(org) && enabled,
    staleTime: STALE_TIMES.live,
  });
}

/** Create the draft POs of the chosen suggestions (online only; the server groups by supplier). */
export function useCreateDrafts(org: string | null) {
  const api = useApi();
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (picks: readonly Pick<Suggestion, "rule" | "qty" | "supplier">[]) => {
      const body = (await unwrap(
        api.POST("/api/v1/o/{org}/inventory/reorder/purchase-orders", {
          params: { path: { org: org as string } },
          // The OpenAPI component "PickRequest" of this body is shadowed by another serializer of
          // the same name (item/location); the view reads {rule, qty, supplier} (reorder_api.py).
          body: {
            lines: picks.map((p) => ({
              rule: p.rule,
              qty: p.qty,
              supplier: p.supplier?.id ?? null,
            })),
          } as unknown as Schema<"CreatePosRequest">,
        }),
      )) as unknown as { orders: DraftOrder[] };
      return body.orders;
    },
    onSuccess: () => {
      if (org) void client.invalidateQueries({ queryKey: suggestionsKey(org) });
    },
  });
}

/** The value a sparkline draws for a metric (the API's figures, as numbers for the drawing only). */
export function trendValues(points: readonly TrendPoint[], metric: Metric): number[] {
  return points.map((p) =>
    Number((metric === "qty" ? p.qty : metric === "margin" ? p.margin : p.revenue) ?? 0),
  );
}
