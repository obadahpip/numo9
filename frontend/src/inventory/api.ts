/**
 * Client for the stock API (H-03-T08, H-04-T13), under `/api/v1/o/<org>/inventory/…`:
 * locations, stock levels (the on-hand pivot) and stock cards. Every call resolves (never throws
 * on an HTTP error). Quantities and costs are decimal strings in the item's base unit.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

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
  | "assembly_receipt";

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
