/**
 * Client for the items catalog API (H-01-T10…T13), under `/api/v1/o/<org>/inventory/…` and
 * `/api/v1/o/<org>/contacts/<id>/prices`. Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ItemType = "tracked" | "untracked" | "service";
export type ItemStatus = "active" | "archived";

export const ITEM_TYPES: readonly ItemType[] = ["tracked", "untracked", "service"];

export interface Ref {
  id: string;
  code?: string;
  name: string;
}

export interface ItemCategoryRef {
  id: string;
  name: string;
  depth: number;
}

/** A row of the items list (`summary` in numo9/items/api.py). */
export type TrackingMode = "none" | "batch" | "serial";

export interface ItemRow {
  id: string;
  code: string;
  name: string;
  type: ItemType;
  sku: string | null;
  barcode: string | null;
  category: ItemCategoryRef | null;
  sales_price: string | null;
  purchase_price: string | null;
  is_sold: boolean;
  is_purchased: boolean;
  status: ItemStatus;
  /** Batch / serial tracking of tracked stock (H-06-T02); absent on older answers. */
  tracking_mode?: TrackingMode;
  archived: boolean;
  /** Stock badge: null until locations & stock on hand (H-03). */
  on_hand: string | null;
  /** H-07-T12: locations below their reorder point (tracked stock), else null. */
  low_stock?: number | null;
  /** Base margin in % (1 dp), null when the price or the cost is missing. */
  margin_pct: string | null;
  image: string | null;
  thumbnail: string | null;
  updated_at: string;
}

export interface ItemAccountRef {
  id: string;
  code: string;
  name: string;
}

export interface ItemTaxCodeRef {
  id: string;
  code: string;
  name: string;
  effective_to: string | null;
}

export interface Item extends ItemRow {
  description: string;
  sales_account: ItemAccountRef | null;
  purchase_account: ItemAccountRef | null;
  inventory_account: ItemAccountRef | null;
  cogs_account: ItemAccountRef | null;
  sales_tax_code: ItemTaxCodeRef | null;
  purchase_tax_code: ItemTaxCodeRef | null;
  sales_tax_key: string;
  purchase_tax_key: string;
  custom_fields: Record<string, unknown>;
  image_urls: Record<string, string> | null;
  archived_at: string | null;
  created_at: string;
  category_path: { id: string; name: string }[];
  /** Units (H-02): the base unit stock is held in, the grids' default units, the precision. */
  base_unit?: { id: string; code: string; name: string } | null;
  purchase_unit?: { id: string; code: string; name: string } | null;
  sales_unit?: { id: string; code: string; name: string } | null;
  quantity_precision?: number;
  /** Why the base unit can't change (movements or lines in it), else null. */
  base_unit_locked?: string | null;
  /** Why the tracking mode can't change (the item has stock movements), else null (H-06-T02). */
  tracking_locked?: string | null;
}

export interface ItemListPage {
  results: ItemRow[];
  count: number;
  next_offset: number | null;
  type_counts: Record<ItemType, number>;
  inventory_included: boolean;
}

export interface ItemListQuery {
  q?: string;
  types?: readonly ItemType[];
  category?: string | null;
  status?: "active" | "archived" | "all";
  sold?: boolean;
  purchased?: boolean;
  ordering?: string;
  limit?: number;
  offset?: number;
}

/** What an item can be saved with (`ItemWriteSerializer`). */
export interface ItemInput {
  code?: string;
  name?: string;
  description?: string;
  type?: ItemType;
  sku?: string | null;
  barcode?: string | null;
  category?: string | null;
  sales_price?: string | null;
  purchase_price?: string | null;
  sales_account?: string | null;
  purchase_account?: string | null;
  inventory_account?: string | null;
  cogs_account?: string | null;
  sales_tax_code?: string | null;
  purchase_tax_code?: string | null;
  is_sold?: boolean;
  is_purchased?: boolean;
  custom_fields?: Record<string, unknown>;
  image?: string | null;
  /** Confirm the account preview: create the proposed inventory / COGS accounts. */
  provision_accounts?: boolean;
  base_unit?: string | null;
  purchase_unit?: string | null;
  sales_unit?: string | null;
  quantity_precision?: number;
  tracking_mode?: TrackingMode;
}

/** An inventory or COGS account a tracked item uses or would create (H-01-T08). */
export interface AccountProposal {
  role: "inventory" | "cogs";
  action: "existing" | "create";
  code: string;
  name: string;
  gifi: string;
  /** The existing account's public id (hex), null when it would be created. */
  account: string | null;
}

export interface AccountPreview {
  accounts: AccountProposal[];
  needs_confirmation: boolean;
}

/** Refusal shapes: field errors, the account preview (400) and the type lock (409). */
export interface ItemRefusal {
  code?: string;
  detail?: string;
  field?: string;
  accounts?: AccountProposal[];
  [field: string]: unknown;
}

export interface Category {
  id: string;
  name: string;
  full_name: string;
  depth: number;
  sort: number;
  parent: string | null;
  item_count: number | null;
}

export interface PriceList {
  id: string;
  name: string;
  currency: string;
  tax_inclusive: boolean;
  is_default: boolean;
  item_count: number | null;
  customer_count: number | null;
}

export interface PriceEntry {
  id: string;
  item: { id: string; code: string; name: string };
  price: string;
  min_qty: string;
  valid_from: string | null;
  valid_to: string | null;
  currency?: string;
}

export interface PriceEntryInput {
  item?: string;
  price?: string;
  min_qty?: string;
  valid_from?: string | null;
  valid_to?: string | null;
}

/** One row of a bulk price change (preview or applied, H-01-T19). */
export interface BulkPriceRow {
  id: string;
  item: { id: string; code: string; name: string };
  min_qty: string;
  old_price: string;
  new_price: string;
}

export interface BulkPriceResult {
  applied: boolean;
  percent: string;
  results: BulkPriceRow[];
  count: number;
}

/** The price of an item on a line, with its source and the line defaults (H-01-T12). */
export interface ResolvedLine {
  item: {
    id: string;
    code: string;
    name: string;
    type: ItemType;
    is_tracked: boolean;
    is_service: boolean;
  };
  description: string;
  account: ItemAccountRef | null;
  tax_code: ItemTaxCodeRef | null;
  tax_key: string;
  price: {
    price: string | null;
    currency: string;
    source: string;
    label: string;
    tax_inclusive: boolean;
  };
}

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

export function itemListUrl(org: string, query: ItemListQuery = {}): string {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.types?.length) params.set("type", query.types.join(","));
  if (query.category) params.set("category", query.category);
  if (query.status && query.status !== "active") params.set("status", query.status);
  if (query.sold !== undefined) params.set("sold", String(query.sold));
  if (query.purchased !== undefined) params.set("purchased", String(query.purchased));
  if (query.ordering && query.ordering !== "code") params.set("ordering", query.ordering);
  if (query.limit) params.set("limit", String(query.limit));
  if (query.offset) params.set("offset", String(query.offset));
  const text = params.toString();
  return `${inv(org)}/items${text ? `?${text}` : ""}`;
}

export function itemUrl(org: string, id: string): string {
  return `/o/${org}/inventory/items/${id}`;
}

export const itemsApi = {
  list: (org: string, query: ItemListQuery = {}): Promise<ApiResult<ItemListPage>> =>
    apiRequest(itemListUrl(org, query)),
  get: (org: string, id: string): Promise<ApiResult<Item>> =>
    apiRequest(`${inv(org)}/items/${enc(id)}`),
  create: (org: string, body: ItemInput): Promise<ApiResult<Item & ItemRefusal>> =>
    apiRequest(`${inv(org)}/items`, { method: "POST", body }),
  update: (org: string, id: string, body: ItemInput): Promise<ApiResult<Item & ItemRefusal>> =>
    apiRequest(`${inv(org)}/items/${enc(id)}`, { method: "PATCH", body }),
  archive: (org: string, id: string): Promise<ApiResult<Item>> =>
    apiRequest(`${inv(org)}/items/${enc(id)}/archive`, { method: "POST" }),
  restore: (org: string, id: string): Promise<ApiResult<Item>> =>
    apiRequest(`${inv(org)}/items/${enc(id)}/restore`, { method: "POST" }),
  accountPreview: (org: string): Promise<ApiResult<AccountPreview>> =>
    apiRequest(`${inv(org)}/items/account-preview`),
  categories: (org: string): Promise<ApiResult<{ results: Category[] }>> =>
    apiRequest(`${inv(org)}/categories`),
  resolve: (
    org: string,
    query: {
      item: string;
      side: "sales" | "purchase";
      contact?: string | null;
      date?: string;
      qty?: string;
      currency?: string;
    },
  ): Promise<ApiResult<ResolvedLine>> => {
    const params = new URLSearchParams({ item: query.item, side: query.side });
    if (query.contact) params.set("contact", query.contact);
    if (query.date) params.set("date", query.date);
    if (query.qty) params.set("qty", query.qty);
    if (query.currency) params.set("currency", query.currency);
    return apiRequest(`${inv(org)}/prices/resolve?${params.toString()}`);
  },
};

export const priceListsApi = {
  list: (org: string): Promise<ApiResult<{ results: PriceList[] }>> =>
    apiRequest(`${inv(org)}/price-lists`),
  create: (org: string, body: Partial<PriceList>): Promise<ApiResult<PriceList>> =>
    apiRequest(`${inv(org)}/price-lists`, { method: "POST", body }),
  update: (org: string, id: string, body: Partial<PriceList>): Promise<ApiResult<PriceList>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}`, { method: "PATCH", body }),
  entries: (org: string, id: string): Promise<ApiResult<{ results: PriceEntry[] }>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}/items`),
  addEntry: (org: string, id: string, body: PriceEntryInput): Promise<ApiResult<PriceEntry>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}/items`, { method: "POST", body }),
  updateEntry: (
    org: string,
    id: string,
    entry: string,
    body: PriceEntryInput,
  ): Promise<ApiResult<PriceEntry>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}/items/${enc(entry)}`, {
      method: "PATCH",
      body,
    }),
  removeEntry: (org: string, id: string, entry: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}/items/${enc(entry)}`, { method: "DELETE" }),
  bulkChange: (
    org: string,
    id: string,
    body: { percent: string; apply: boolean; items?: string[] },
  ): Promise<ApiResult<BulkPriceResult>> =>
    apiRequest(`${inv(org)}/price-lists/${enc(id)}/bulk-change`, { method: "POST", body }),
  assign: (
    org: string,
    contact: string,
    priceList: string | null,
  ): Promise<ApiResult<{ price_list: PriceList | null }>> =>
    apiRequest(`/api/v1/o/${enc(org)}/contacts/${enc(contact)}/price-list`, {
      method: "PUT",
      body: { price_list: priceList },
    }),
};

// ---- units of measure (H-02-T10) ----------------------------------------------------------------

export type UnitDimension = "count" | "mass" | "volume" | "length" | "time";

export interface UnitRef {
  id: string;
  code: string;
  name: string;
}

/** A unit of the catalogue (`unit_body` in numo9/items/units_api.py). */
export interface UnitRow extends UnitRef {
  name_i18n: Record<string, string>;
  dimension: UnitDimension;
  is_system: boolean;
  position: number;
  aliases: string[];
  in_use: { items: number; lines: number } | null;
  conversions: string[];
}

export interface UnitInput {
  code?: string;
  name?: string;
  name_i18n?: Record<string, string>;
  dimension?: UnitDimension;
}

export interface Conversion {
  id: string;
  item: { id: string; code: string; name: string } | null;
  scope: "item" | "global";
  from_unit: UnitRef;
  to_unit: UnitRef;
  factor: string;
  label: string;
}

export interface ConversionInput {
  item?: string | null;
  from_unit?: string;
  to_unit?: string;
  factor?: string;
}

export interface ConvertResult {
  quantity: string;
  from: UnitRef;
  to: UnitRef;
  factor: string;
  result: string;
  residual: string;
  path: string[];
  steps: { from: string; to: string; factor: string; scope: "item" | "global" }[];
  text: string;
}

/** A 409 / 400 refusal with a rule code (`inventory.unit.in_use`, `inventory.unit.no_conversion`). */
export interface CodedRefusal {
  code?: string;
  detail?: string;
}

export const unitsApi = {
  list: (org: string): Promise<ApiResult<{ results: UnitRow[]; counts: Record<string, number> }>> =>
    apiRequest(`${inv(org)}/units`),
  create: (org: string, body: UnitInput): Promise<ApiResult<UnitRow>> =>
    apiRequest(`${inv(org)}/units`, { method: "POST", body }),
  update: (org: string, id: string, body: UnitInput): Promise<ApiResult<UnitRow>> =>
    apiRequest(`${inv(org)}/units/${enc(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<CodedRefusal>> =>
    apiRequest(`${inv(org)}/units/${enc(id)}`, { method: "DELETE" }),
  conversions: (org: string, item?: string): Promise<ApiResult<{ results: Conversion[] }>> =>
    apiRequest(`${inv(org)}/conversions${item ? `?item=${enc(item)}` : ""}`),
  addConversion: (org: string, body: ConversionInput): Promise<ApiResult<Conversion>> =>
    apiRequest(`${inv(org)}/conversions`, { method: "POST", body }),
  removeConversion: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${inv(org)}/conversions/${enc(id)}`, { method: "DELETE" }),
  convert: (
    org: string,
    query: { item?: string; qty: string; from?: string; to?: string },
  ): Promise<ApiResult<ConvertResult & CodedRefusal>> => {
    const params = new URLSearchParams({ qty: query.qty });
    if (query.item) params.set("item", query.item);
    if (query.from) params.set("from", query.from);
    if (query.to) params.set("to", query.to);
    return apiRequest(`${inv(org)}/units/convert?${params.toString()}`);
  },
};
