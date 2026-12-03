/**
 * Client for the fixed-asset register API (I-01-T14), under `/api/v1/o/<org>/assets`,
 * `/asset-types` and `/cca-classes`. Every call resolves (never throws on an HTTP error). Shapes
 * mirror `summary` / `detail` in backend/numo9/assets/api.py.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type AssetStatus = "draft" | "registered" | "disposed";
export type BookMethod = "sl" | "db";
export type Convention = "full_month" | "half_month";

export const ASSET_STATUSES: readonly AssetStatus[] = ["draft", "registered", "disposed"];

export interface Ref {
  id: string;
  name: string;
  code?: string;
}

export interface AssetSource {
  kind: "bill" | "journal" | "";
  bill?: string;
  bill_number?: string;
  bill_line?: string;
  entry?: string;
  entry_number?: number | null;
  line_id?: number | null;
}

export interface CCAClass {
  id: number;
  class_no: string;
  description: string;
  rate: string | null;
  method: BookMethod;
  rate_label: string;
  label: string;
  half_year_rule: boolean;
  aii_eligible: boolean;
  immediate_expensing_eligible: boolean;
  cost_cap: string | null;
  effective_from: string;
  effective_to: string | null;
}

/** A row of the register. */
export interface AssetRow {
  id: string;
  number: string;
  name: string;
  asset_type: Ref;
  status: AssetStatus;
  serial_number: string;
  location: string;
  purchase_date: string | null;
  in_service_date: string | null;
  cost: string;
  book_method: BookMethod;
  cca_class: { class_no: string; rate: string | null } | null;
  source: AssetSource;
  updated_at: string;
}

export interface Asset extends Omit<AssetRow, "cca_class"> {
  residual_value: string;
  book_rate: string | null;
  useful_life_months: number | null;
  convention: Convention;
  cca_class: CCAClass | null;
  half_year_rule: boolean;
  aii_flag: boolean;
  immediate_expensing: boolean;
  opening_accum_dep: string;
  accounts: { cost: Ref | null; accumulated: Ref | null; expense: Ref | null };
  registered_at: string | null;
  registered_by: string | null;
  bought_before_start: boolean;
  start_date: string;
  can_edit: boolean;
  can_register: boolean;
  can_delete: boolean;
  /** A registered asset can be disposed of (I-05-T10). */
  can_dispose?: boolean;
  created_at: string;
}

export interface AssetListPage {
  results: AssetRow[];
  count: number;
  next_offset: number | null;
  status_counts: Record<AssetStatus, number>;
  total_cost: string;
}

export interface AssetListQuery {
  q?: string;
  statuses?: AssetStatus[];
  assetType?: string | null;
  ccaClass?: string | null;
  ordering?: string;
  limit?: number;
  offset?: number;
}

/** What the form sends; every field optional on PATCH. */
export interface AssetInput {
  number?: string;
  name?: string;
  asset_type?: string;
  serial_number?: string;
  location?: string;
  purchase_date?: string | null;
  in_service_date?: string | null;
  cost?: string;
  residual_value?: string;
  book_method?: BookMethod;
  book_rate?: string | null;
  useful_life_months?: number | null;
  convention?: Convention;
  cca_class_no?: string;
  half_year_rule?: boolean;
  aii_flag?: boolean;
  immediate_expensing?: boolean;
  opening_accum_dep?: string;
  /** Create only: register right after saving. */
  register?: boolean;
}

/** Refusals: `{field: [message]}` (400) or `{code, detail}` (409). */
export interface AssetRefusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

export interface Overview {
  start_date: string;
  start_source: "conversion" | "fiscal_year";
  setup_required: boolean;
  status_counts: Record<AssetStatus, number>;
  empty: boolean;
  asset_types: number;
}

export interface OffendingLine {
  entry: string;
  entry_number: number | null;
  date: string | null;
  line_id: number;
  account: string;
  debit: string;
  credit: string;
  description: string;
  source_type: string;
}

export interface ReconciliationRow {
  asset_type_id: string;
  asset_type: string;
  cost_account: string;
  accum_account: string;
  assets: number;
  register_cost: string;
  gl_cost: string;
  cost_difference: string;
  register_accum: string;
  gl_accum: string;
  accum_difference: string;
  balanced: boolean;
  shared: boolean;
  offending: OffendingLine[];
  more: boolean;
}

export interface Reconciliation {
  as_of: string;
  balanced: boolean;
  register_cost: string;
  gl_cost: string;
  register_accum: string;
  gl_accum: string;
  register_nbv: string;
  gl_nbv: string;
  difference: string;
  rows: ReconciliationRow[];
}

export interface PreviewRow {
  start: string;
  end: string;
  book_opening_nbv: string | null;
  book_charge: string | null;
  book_closing_nbv: string | null;
  ucc_opening: string | null;
  cca: string | null;
  ucc_closing: string | null;
}

export interface SchedulePreview {
  rows: PreviewRow[];
  totals: { book_charge: string; cca: string };
  problems: { book?: string[]; tax?: string[] };
}

export interface AssetType {
  id: string;
  name: string;
  cost_account: Ref | null;
  accum_dep_account: Ref | null;
  dep_expense_account: Ref | null;
  default_book_method: BookMethod;
  default_book_rate: string | null;
  default_useful_life_months: number | null;
  default_cca_class_no: string;
  template_key: string;
  assets: number;
  /** The published depreciation template's row a new asset of the type starts from today
   * (I-04-T06), or null when the type's own defaults apply (list endpoint only). */
  starting?: StartingDefaults | null;
}

export interface StartingDefaults {
  book_method: BookMethod;
  book_rate: string | null;
  useful_life_months: number | null;
  convention: Convention;
  residual_pct: string;
  cca_class_no: string;
  half_year_rule: boolean | null;
  template: { id: string; level: "organisation" | "practice"; tax_year: number; number: number };
}

export interface BillLink {
  line: string;
  position: number;
  asset_account: boolean;
  asset_type: Ref | null;
  remaining: string | null;
  assets: AssetRow[];
}

export interface BillLinks {
  bill: string;
  posted: boolean;
  lines: BillLink[];
}

export interface SplitInput {
  name?: string;
  cost?: string | null;
  serial_number?: string;
  location?: string;
}

const enc = encodeURIComponent;
const orgBase = (org: string) => `/api/v1/o/${enc(org)}`;
const base = (org: string) => `${orgBase(org)}/assets`;

/** The register screen. */
export function registerUrl(org: string): string {
  return `/o/${org}/accounting/fixed-assets`;
}

/** An asset's page (the form). */
export function assetUrl(org: string, id: string): string {
  return `/o/${org}/accounting/fixed-assets/${id}`;
}

/** The new-asset form; `document` opens it beside an inbox document (I-01-T12). */
export function newAssetUrl(org: string, document?: string | null): string {
  const url = `/o/${org}/accounting/fixed-assets/new`;
  return document ? `${url}?document=${enc(document)}` : url;
}

export function importUrl(org: string): string {
  return `/o/${org}/accounting/fixed-assets/import`;
}

export function assetListUrl(org: string, query: AssetListQuery = {}): string {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.statuses?.length) params.set("status", query.statuses.join(","));
  if (query.assetType) params.set("asset_type", query.assetType);
  if (query.ccaClass) params.set("cca_class", query.ccaClass);
  if (query.ordering && query.ordering !== "number") params.set("ordering", query.ordering);
  if (query.limit) params.set("limit", String(query.limit));
  if (query.offset) params.set("offset", String(query.offset));
  const text = params.toString();
  return text ? `${base(org)}?${text}` : base(org);
}

export const assetsApi = {
  list: (org: string, query: AssetListQuery = {}): Promise<ApiResult<AssetListPage>> =>
    apiRequest(assetListUrl(org, query)),
  get: (org: string, id: string): Promise<ApiResult<Asset>> =>
    apiRequest(`${base(org)}/${enc(id)}`),
  create: (org: string, body: AssetInput): Promise<ApiResult<Asset & AssetRefusal>> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: AssetInput): Promise<ApiResult<Asset & AssetRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<AssetRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "DELETE" }),
  register: (
    org: string,
    id: string,
    body: { bill_line?: string; journal_entry?: string; line_id?: number } = {},
  ): Promise<ApiResult<Asset & AssetRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/register`, { method: "POST", body }),
  overview: (org: string): Promise<ApiResult<Overview>> => apiRequest(`${base(org)}/overview`),
  reconciliation: (org: string, asOf?: string): Promise<ApiResult<Reconciliation>> =>
    apiRequest(`${base(org)}/reconciliation${asOf ? `?as_of=${enc(asOf)}` : ""}`),
  preview: (
    org: string,
    body: AssetInput & { id?: string },
  ): Promise<ApiResult<SchedulePreview & AssetRefusal>> =>
    apiRequest(`${base(org)}/schedule-preview`, { method: "POST", body }),
  billLinks: (org: string, bill: string): Promise<ApiResult<BillLinks>> =>
    apiRequest(`${base(org)}/bill-links?bill=${enc(bill)}`),
  fromBillLine: (
    org: string,
    body: {
      bill_line: string;
      count?: number;
      splits?: SplitInput[];
      asset_type?: string;
      register?: boolean;
    },
  ): Promise<ApiResult<{ results: AssetRow[] } & AssetRefusal>> =>
    apiRequest(`${base(org)}/from-bill-line`, { method: "POST", body }),
  fromDocument: (
    org: string,
    body: AssetInput & { document: string },
  ): Promise<ApiResult<Asset & AssetRefusal>> =>
    apiRequest(`${base(org)}/from-document`, { method: "POST", body }),
  types: (org: string): Promise<ApiResult<{ results: AssetType[] }>> =>
    apiRequest(`${orgBase(org)}/asset-types`),
  ccaClasses: (
    org: string,
    query: { on?: string; q?: string; all?: boolean } = {},
  ): Promise<ApiResult<{ results: CCAClass[] }>> => {
    const params = new URLSearchParams();
    if (query.on) params.set("on", query.on);
    if (query.q) params.set("q", query.q);
    if (query.all) params.set("all", "true");
    const text = params.toString();
    return apiRequest(`${orgBase(org)}/cca-classes${text ? `?${text}` : ""}`);
  },
};

/** The first message of a 400 body for a field (or any field when none is named). */
export function fieldError(body: unknown, field?: string): string | undefined {
  if (typeof body !== "object" || body === null) return undefined;
  const record = body as Record<string, unknown>;
  const pick = (value: unknown): string | undefined =>
    Array.isArray(value) && typeof value[0] === "string" ? value[0] : undefined;
  if (field) return pick(record[field]);
  for (const value of Object.values(record)) {
    const found = pick(value);
    if (found) return found;
  }
  return typeof record.detail === "string" ? record.detail : undefined;
}
