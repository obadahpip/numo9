/**
 * Client for the stock API (H-03-T08, H-04-T13), under `/api/v1/o/<org>/inventory/…`:
 * locations, stock levels (the on-hand pivot) and stock cards. Every call resolves (never throws
 * on an HTTP error). Quantities and costs are decimal strings in the item's base unit.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { TrackingValue } from "./trackingApi";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export type LocationStatus = "active" | "archived";

/** A location of the tree (`location_body` in numo9/inventory/api.py). */
export interface LocationRow {
  id: string;
  code: string;
  name: string;
  parent: string | null;
  depth: number;
  path: string;
  is_default: boolean;
  status: LocationStatus;
  address_line1: string;
  address_line2: string;
  city: string;
  province: string;
  postal_code: string;
  country: string;
  on_hand: string;
  items_in_stock: number;
}

export interface LocationInput {
  code?: string;
  name?: string;
  parent?: string | null;
  address_line1?: string;
  city?: string;
  province?: string;
  postal_code?: string;
}

/** `{"code", "detail"}` refusals (409 has stock / default needed) or field errors (400). */
export interface StockRefusal {
  code?: string | string[];
  detail?: string;
  [field: string]: unknown;
}

export interface StockItemRef {
  id: string;
  code: string;
  name: string;
  sku: string | null;
  base_unit: string | null;
  allow_backorder?: boolean;
}

export interface StockLevelRow {
  item: string;
  location: string;
  qty_on_hand: string;
  qty_reserved: string;
  qty_available: string;
  qty_on_order: string;
}

export interface StockLevels {
  as_at: string | null;
  locations: LocationRow[];
  items: StockItemRef[];
  results: StockLevelRow[];
}

export interface SourceRef {
  type: string;
  id: string;
  label: string;
  url: string | null;
}

export interface JournalRef {
  id: string;
  number: string;
  url: string | null;
}

export type MovementType =
  | "receipt"
  | "issue"
  | "adjustment"
  | "transfer_out"
  | "transfer_in"
  | "assembly_issue"
  | "assembly_receipt"
  | "revaluation";

export interface MovementRow {
  id: string;
  date: string;
  type: MovementType;
  type_label: string;
  item: StockItemRef;
  location: { id: string; code: string; name: string };
  qty: string;
  qty_in: string | null;
  qty_out: string | null;
  unit_cost: string;
  total_cost: string;
  source: SourceRef | null;
  journal: JournalRef | null;
  reversal_of: string | null;
  reversed_by: string | null;
  description: string;
  created_at: string;
  running?: string;
  /** H-05: where the cost came from; a revaluation names the movement it adjusts. */
  cost_basis?: string;
  adjusts?: string | null;
}

export interface StockCard {
  item: StockItemRef;
  tiles: { on_hand: string; reserved: string; available: string; on_order: string };
  opening: string;
  closing: string;
  results: MovementRow[];
}

export interface StockQuery {
  location?: string;
  includeInside?: boolean;
  asAt?: string;
  q?: string;
  item?: string;
}

export interface CardQuery {
  location?: string;
  includeInside?: boolean;
  from?: string;
  to?: string;
  type?: MovementType | "";
}

function params(values: Record<string, string | undefined>): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value) query.set(key, value);
  const text = query.toString();
  return text ? `?${text}` : "";
}

export const stockApi = {
  locations: (
    org: string,
    status: "active" | "archived" | "all" = "active",
  ): Promise<ApiResult<{ results: LocationRow[]; counts: { active: number; archived: number } }>> =>
    apiRequest(`${inv(org)}/locations${params({ status })}`),
  createLocation: (
    org: string,
    body: LocationInput,
  ): Promise<ApiResult<LocationRow & StockRefusal>> =>
    apiRequest(`${inv(org)}/locations`, { method: "POST", body }),
  updateLocation: (
    org: string,
    id: string,
    body: LocationInput,
  ): Promise<ApiResult<LocationRow & StockRefusal>> =>
    apiRequest(`${inv(org)}/locations/${enc(id)}`, { method: "PATCH", body }),
  archiveLocation: (
    org: string,
    id: string,
    newDefault?: string,
  ): Promise<ApiResult<LocationRow & StockRefusal>> =>
    apiRequest(`${inv(org)}/locations/${enc(id)}/archive`, {
      method: "POST",
      body: newDefault ? { new_default: newDefault } : {},
    }),
  restoreLocation: (org: string, id: string): Promise<ApiResult<LocationRow & StockRefusal>> =>
    apiRequest(`${inv(org)}/locations/${enc(id)}/restore`, { method: "POST", body: {} }),
  makeDefault: (org: string, id: string): Promise<ApiResult<LocationRow & StockRefusal>> =>
    apiRequest(`${inv(org)}/locations/${enc(id)}/make-default`, { method: "POST", body: {} }),
  stockLevels: (org: string, query: StockQuery = {}): Promise<ApiResult<StockLevels>> =>
    apiRequest(
      `${inv(org)}/stock-levels${params({
        location: query.location,
        include_inside: query.includeInside === false ? "0" : undefined,
        as_at: query.asAt,
        q: query.q,
        item: query.item,
      })}`,
    ),
  stockCard: (org: string, item: string, query: CardQuery = {}): Promise<ApiResult<StockCard>> =>
    apiRequest(
      `${inv(org)}/items/${enc(item)}/stock-card${params({
        location: query.location,
        include_inside: query.includeInside === false ? "0" : undefined,
        from: query.from,
        to: query.to,
        type: query.type || undefined,
      })}`,
    ),
};

/** The first message of a refusal: `detail`, else the first field error. */
export function refusal(body: unknown): string {
  if (typeof body !== "object" || body === null) return "";
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string" && record.detail) return record.detail;
  for (const [key, value] of Object.entries(record)) {
    if (key === "code" && typeof value === "string") continue;
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}

// ---- adjustments, transfers, movements (H-04-T13) -----------------------------------------------

export type DocumentStatus = "draft" | "posted" | "reversed";
export type DocumentKind = "adjustments" | "transfers";

export interface ReasonRow {
  id: string;
  code: string;
  label: string;
  is_system: boolean;
  account: { id: string; code: string; name: string } | null;
}

export interface DocumentLineRow {
  id: string;
  position: number;
  item: StockItemRef & { tracking_mode?: "none" | "batch" | "serial" };
  unit: { id: string; code: string } | null;
  quantity: string;
  base_qty: string | null;
  unit_cost: string | null;
  description: string;
  on_hand: string;
  /** Batches / serial numbers of a batch- or serial-tracked item (H-06). */
  tracking?: TrackingValue;
}

export interface StockDocument {
  id: string;
  kind: "adjustment" | "transfer";
  number: string;
  status: DocumentStatus;
  date: string;
  reference: string;
  notes: string;
  version: number;
  posted_at: string | null;
  posted_by: string | null;
  reversed_at: string | null;
  reversed_by: string | null;
  reversal_reason: string;
  reversal_date: string | null;
  lines: DocumentLineRow[];
  movements_url: string;
  location?: { id: string; code: string; name: string };
  reason?: ReasonRow | null;
  journal?: JournalRef | null;
  reversal_journal?: JournalRef | null;
  value?: string;
  from_location?: { id: string; code: string; name: string };
  to_location?: { id: string; code: string; name: string };
}

export interface DocumentLineInput {
  item: string;
  unit?: string | null;
  quantity: string;
  unit_cost?: string | null;
  description?: string;
  tracking?: TrackingValue;
}

export interface DocumentInput {
  date?: string;
  reference?: string;
  notes?: string;
  version?: number;
  lines?: DocumentLineInput[];
  location?: string;
  reason?: string | null;
  from_location?: string;
  to_location?: string;
}

export interface MovementQuery {
  type?: string;
  location?: string;
  item?: string;
  from?: string;
  to?: string;
  sourceType?: string;
  sourceId?: string;
  journal?: string;
  q?: string;
  limit?: number;
  offset?: number;
}

export interface MovementPage {
  results: MovementRow[];
  count: number;
  counts: Record<string, number>;
  next_offset: number | null;
}

export const documentsApi = {
  reasons: (org: string): Promise<ApiResult<{ results: ReasonRow[] }>> =>
    apiRequest(`${inv(org)}/adjustment-reasons`),
  list: (
    org: string,
    kind: DocumentKind,
    status = "",
  ): Promise<ApiResult<{ results: StockDocument[]; counts: Record<DocumentStatus, number> }>> =>
    apiRequest(`${inv(org)}/${kind}${params({ status })}`),
  get: (org: string, kind: DocumentKind, id: string): Promise<ApiResult<StockDocument>> =>
    apiRequest(`${inv(org)}/${kind}/${enc(id)}`),
  create: (
    org: string,
    kind: DocumentKind,
    body: DocumentInput,
  ): Promise<ApiResult<StockDocument & StockRefusal>> =>
    apiRequest(`${inv(org)}/${kind}`, { method: "POST", body }),
  update: (
    org: string,
    kind: DocumentKind,
    id: string,
    body: DocumentInput,
  ): Promise<ApiResult<StockDocument & StockRefusal>> =>
    apiRequest(`${inv(org)}/${kind}/${enc(id)}`, { method: "PATCH", body }),
  post: (
    org: string,
    kind: DocumentKind,
    id: string,
  ): Promise<ApiResult<StockDocument & StockRefusal>> =>
    apiRequest(`${inv(org)}/${kind}/${enc(id)}/post`, { method: "POST", body: {} }),
  reverse: (
    org: string,
    kind: DocumentKind,
    id: string,
    body: { reason: string; date?: string },
  ): Promise<ApiResult<StockDocument & StockRefusal>> =>
    apiRequest(`${inv(org)}/${kind}/${enc(id)}/reverse`, { method: "POST", body }),
  movements: (org: string, query: MovementQuery = {}): Promise<ApiResult<MovementPage>> =>
    apiRequest(
      `${inv(org)}/movements${params({
        type: query.type,
        location: query.location,
        item: query.item,
        from: query.from,
        to: query.to,
        source_type: query.sourceType,
        source_id: query.sourceId,
        journal: query.journal,
        q: query.q,
        limit: query.limit ? String(query.limit) : undefined,
        offset: query.offset ? String(query.offset) : undefined,
      })}`,
    ),
};
