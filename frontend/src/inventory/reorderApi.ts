/**
 * Client for the reorder and stock-take APIs (H-07-T11), under `/api/v1/o/<org>/inventory/…`:
 * an item's reorder rules, low-stock alerts, reorder suggestions, draft purchase orders from
 * suggestions, stock takes and their workflow steps, the stock-take settings. Every call resolves
 * (never throws on an HTTP error). Quantities are decimal strings in the item's base unit.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { StockRefusal } from "./api";
import type { EoqExplanation, FormulaVersionRef } from "./eoqApi";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

function query(params: Record<string, string | number | boolean | undefined>): string {
  const pairs = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
  return pairs.length ? `?${new URLSearchParams(pairs.map(([k, v]) => [k, String(v)]))}` : "";
}

export interface LocationRef {
  id: string;
  code: string;
  name: string;
}

export interface ItemRef {
  id: string;
  code: string;
  name: string;
  sku: string | null;
  base_unit: string | null;
}

export type AlertBasis = "on_hand" | "available";

export interface ReorderRuleBody {
  id: string;
  reorder_point: string;
  reorder_qty: string;
  max_level: string | null;
  use_eoq: boolean;
  alert_on: AlertBasis;
}

export interface AlertBody {
  id: string;
  status: "open" | "resolved";
  qty: string;
  reorder_point: string;
  basis: AlertBasis;
  opened_at: string;
  resolved_at: string | null;
}

/** One location of an item's reorder card. */
export interface ItemRuleRow {
  location: LocationRef;
  rule: ReorderRuleBody | null;
  on_hand: string;
  available: string;
  alert: AlertBody | null;
}

export interface ItemRules {
  item: ItemRef;
  tracked: boolean;
  locations: ItemRuleRow[];
}

export interface RuleInput {
  location: string;
  reorder_point: string;
  reorder_qty: string;
  max_level: string | null;
  use_eoq: boolean;
  alert_on: AlertBasis;
}

export interface AlertRow extends AlertBody {
  item: ItemRef;
  location: LocationRef;
}

export interface AlertList {
  count: number;
  counts: Record<"open" | "resolved", number>;
  items_below: number;
  results: AlertRow[];
}

export type EoqStatus = "off" | "used" | "withheld" | "unavailable";

export interface SupplierRef {
  id: string;
  name: string;
}

export interface SuggestionRow {
  rule: string;
  item: ItemRef;
  location: LocationRef;
  on_hand: string;
  available: string;
  on_order: string;
  reorder_point: string;
  reorder_qty: string;
  max_level: string | null;
  alert_on: AlertBasis;
  eoq: string | null;
  eoq_status: EoqStatus;
  moq: string | null;
  base_qty: string;
  qty: string;
  below: boolean;
  covered: boolean;
  supplier: SupplierRef | null;
  unit_cost: string | null;
  amount: string;
  /** H-11-T10: why the EOQ is withheld (eoq_status "withheld"). */
  eoq_message?: string;
  /** H-11: the EOQ engine's safety stock and reorder point (null without EOQ). */
  safety_stock?: string | null;
  eoq_reorder_point?: string | null;
  /** Formula key → the version the suggestion used. */
  formula_versions?: Record<string, FormulaVersionRef>;
  explanation?: EoqExplanation | null;
}

export interface SuggestionGroup {
  supplier: SupplierRef | null;
  total: string;
  rows: SuggestionRow[];
}

export interface Suggestions {
  count: number;
  groups: SuggestionGroup[];
}

export interface PickInput {
  rule: string;
  qty?: string | null;
  supplier?: string | null;
}

export interface DraftOrder {
  id: string;
  status: string;
  supplier: SupplierRef;
  lines: number;
  total: string;
  url: string;
}

export type StockTakeStatus = "draft" | "counting" | "submitted" | "approved" | "cancelled";

export interface StockTakeRow {
  id: string;
  number: string;
  status: StockTakeStatus;
  location: LocationRef;
  blind: boolean;
  started_at: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  created_at: string | null;
}

export interface StockTakeLine {
  id: string;
  position: number;
  item: ItemRef & { barcode: string; tracking_mode: "none" | "batch" | "serial" };
  batch: { id: string; number: string } | null;
  serial: { id: string; number: string } | null;
  snapshot_qty: string | null;
  counted_qty: string | null;
  counted_by: string | null;
  counted_at: string | null;
  moved_qty: string | null;
  expected_qty: string | null;
  variance: string | null;
}

export interface StockTake extends StockTakeRow {
  notes: string;
  version: number;
  started_by: string | null;
  submitted_by: string | null;
  approved_by: string | null;
  cancelled_at: string | null;
  adjustment: { id: string; number: string } | null;
  show_system: boolean;
  can_approve: boolean;
  summary: { lines: number; counted: number; variances: number | null };
  lines: StockTakeLine[];
}

export interface StockTakeList {
  count: number;
  counts: Record<StockTakeStatus, number>;
  results: StockTakeRow[];
}

export type StockTakeStep = "start" | "reopen" | "approve" | "cancel";

export const reorderApi = {
  itemRules: (org: string, item: string): Promise<ApiResult<ItemRules>> =>
    apiRequest<ItemRules>(`${inv(org)}/items/${enc(item)}/reorder-rules`),
  saveItemRules: (
    org: string,
    item: string,
    rules: RuleInput[],
  ): Promise<ApiResult<ItemRules & StockRefusal>> =>
    apiRequest<ItemRules & StockRefusal>(`${inv(org)}/items/${enc(item)}/reorder-rules`, {
      method: "PUT",
      body: { rules },
    }),
  alerts: (
    org: string,
    params: { status?: string; item?: string; location?: string } = {},
  ): Promise<ApiResult<AlertList>> =>
    apiRequest<AlertList>(`${inv(org)}/low-stock-alerts${query(params)}`),
  suggestions: (
    org: string,
    params: { location?: string; all?: boolean } = {},
  ): Promise<ApiResult<Suggestions>> =>
    apiRequest<Suggestions>(
      `${inv(org)}/reorder/suggestions${query({ location: params.location, all: params.all ? "1" : undefined })}`,
    ),
  createOrders: (
    org: string,
    lines: PickInput[],
  ): Promise<ApiResult<{ orders: DraftOrder[] } & StockRefusal>> =>
    apiRequest<{ orders: DraftOrder[] } & StockRefusal>(`${inv(org)}/reorder/purchase-orders`, {
      method: "POST",
      body: { lines },
    }),
};

export const stockTakeApi = {
  list: (
    org: string,
    params: { status?: string; location?: string } = {},
  ): Promise<ApiResult<StockTakeList>> =>
    apiRequest<StockTakeList>(`${inv(org)}/stock-takes${query(params)}`),
  create: (
    org: string,
    body: { location: string; blind: boolean; notes?: string },
  ): Promise<ApiResult<StockTake & StockRefusal>> =>
    apiRequest<StockTake & StockRefusal>(`${inv(org)}/stock-takes`, { method: "POST", body }),
  get: (org: string, id: string): Promise<ApiResult<StockTake>> =>
    apiRequest<StockTake>(`${inv(org)}/stock-takes/${enc(id)}`),
  step: (
    org: string,
    id: string,
    step: StockTakeStep,
  ): Promise<ApiResult<StockTake & StockRefusal>> =>
    apiRequest<StockTake & StockRefusal>(`${inv(org)}/stock-takes/${enc(id)}/${step}`, {
      method: "POST",
      body: {},
    }),
  count: (
    org: string,
    id: string,
    lines: { id: string; counted_qty: string }[],
  ): Promise<ApiResult<StockTake & StockRefusal>> =>
    apiRequest<StockTake & StockRefusal>(`${inv(org)}/stock-takes/${enc(id)}/count`, {
      method: "POST",
      body: { lines },
    }),
  addLine: (
    org: string,
    id: string,
    body: { item: string; qty: string; batch?: string; serial?: string },
  ): Promise<ApiResult<StockTake & StockRefusal>> =>
    apiRequest<StockTake & StockRefusal>(`${inv(org)}/stock-takes/${enc(id)}/lines`, {
      method: "POST",
      body,
    }),
  submit: (
    org: string,
    id: string,
    zeroUncounted = false,
  ): Promise<ApiResult<StockTake & StockRefusal>> =>
    apiRequest<StockTake & StockRefusal>(`${inv(org)}/stock-takes/${enc(id)}/submit`, {
      method: "POST",
      body: { zero_uncounted: zeroUncounted },
    }),
  sheetUrl: (org: string, id: string): string => `${inv(org)}/stock-takes/${enc(id)}/sheet`,
};

/** The refusal's message: `detail`, else the first field error. */
export function refusalText(body: StockRefusal | null | undefined): string {
  if (!body) return "";
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}
