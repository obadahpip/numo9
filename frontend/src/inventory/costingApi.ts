/**
 * Client for the costing API (H-05-T12), under `/api/v1/o/<org>/inventory/…`: costing settings,
 * landed cost (receipts picker, preview, apply, list, reverse) and "Why this cost?". Every call
 * resolves (never throws on an HTTP error). Amounts are decimal strings.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { LocationRow, SourceRef, StockItemRef, StockRefusal } from "./api";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export type CostingMethod = "average" | "fifo";
export type LandedCostBasis = "value" | "quantity" | "weight";

export interface Regime {
  method: CostingMethod;
  method_label: string;
  per_location: boolean;
  effective_from: string | null;
}

export interface CostingSettings {
  current: Regime;
  scheduled: Regime[];
  history: (Regime & { set_by: string | null; set_at: string; in_force: boolean })[];
  fiscal_year_starts: string[];
  latest_movement: string | null;
}

export interface CostingChange {
  method: CostingMethod;
  per_location: boolean;
  effective_from: string;
}

export interface ReceiptRef {
  id: string;
  date: string;
  item: StockItemRef;
  location: Pick<LocationRow, "id" | "code" | "name">;
  qty: string;
  value: string;
  source: SourceRef | null;
  same_supplier?: boolean;
}

export interface LandedCostRequest {
  bill_line: string;
  receipts: string[];
  basis: LandedCostBasis;
  weights?: Record<string, string>;
  date?: string | null;
}

export interface LandedCostLine {
  receipt: ReceiptRef;
  basis_value: string;
  weight?: string | null;
  amount: string;
  on_hand_qty: string;
  to_inventory: string;
  to_cogs: string;
}

export interface LandedCostPlan {
  bill_line: string;
  basis: LandedCostBasis;
  amount: string;
  date: string;
  to_inventory: string;
  to_cogs: string;
  lines: LandedCostLine[];
}

export interface JournalLink {
  id: string;
  number: string;
  url: string | null;
}

export interface LandedCostAllocation extends Omit<LandedCostPlan, "lines"> {
  id: string;
  status: "applied" | "reversed";
  journal: JournalLink | null;
  reversal_journal: JournalLink | null;
  lines: LandedCostLine[];
}

export interface CostLayerTake {
  receipt: string | null;
  date: string | null;
  qty: string;
  unit_cost: string;
  value: string;
  opening: boolean;
}

export interface CostCorrection {
  id: string;
  date: string;
  amount: string;
  description: string;
  journal: JournalLink | null;
}

/** `numo9.inventory.explain.explain` — the numbers behind one movement's cost. */
export interface CostExplanation {
  movement: string;
  type: string;
  date: string;
  method: CostingMethod;
  method_label: string;
  per_location: boolean;
  scope: Pick<LocationRow, "id" | "code" | "name"> | null;
  cost_basis: string;
  cost_basis_label: string;
  before: { qty: string; value: string; average: string };
  qty: string;
  unit_cost: string;
  total_cost: string;
  effective_total: string;
  effective_unit_cost: string;
  expected_total: string;
  recalculation_pending: boolean;
  backordered: string;
  layers: CostLayerTake[];
  fills: { issue: string | null; qty: string; provisional: string; actual: string }[];
  corrections: CostCorrection[];
  correction_of?: string;
}

export const costingApi = {
  settings: (org: string): Promise<ApiResult<CostingSettings>> =>
    apiRequest(`${inv(org)}/costing-settings`),
  changeSettings: (
    org: string,
    body: CostingChange,
  ): Promise<ApiResult<CostingSettings & StockRefusal>> =>
    apiRequest(`${inv(org)}/costing-settings`, { method: "PUT", body }),
  receipts: (
    org: string,
    billLine: string,
    q = "",
  ): Promise<ApiResult<{ bill_line: string; results: ReceiptRef[] }>> =>
    apiRequest(
      `${inv(org)}/landed-costs/receipts?bill_line=${enc(billLine)}${q ? `&q=${enc(q)}` : ""}`,
    ),
  preview: (
    org: string,
    body: LandedCostRequest,
  ): Promise<ApiResult<LandedCostPlan & StockRefusal>> =>
    apiRequest(`${inv(org)}/landed-costs/preview`, { method: "POST", body }),
  apply: (
    org: string,
    body: LandedCostRequest,
  ): Promise<ApiResult<LandedCostAllocation & StockRefusal>> =>
    apiRequest(`${inv(org)}/landed-costs`, { method: "POST", body }),
  allocations: (
    org: string,
    bill: string,
  ): Promise<ApiResult<{ results: LandedCostAllocation[] }>> =>
    apiRequest(`${inv(org)}/landed-costs?bill=${enc(bill)}`),
  reverse: (
    org: string,
    id: string,
    reason: string,
  ): Promise<ApiResult<LandedCostAllocation & StockRefusal>> =>
    apiRequest(`${inv(org)}/landed-costs/${enc(id)}/reverse`, {
      method: "POST",
      body: { reason },
    }),
  explain: (org: string, movement: string): Promise<ApiResult<CostExplanation>> =>
    apiRequest(`${inv(org)}/movements/${enc(movement)}/cost-explain`),
};
