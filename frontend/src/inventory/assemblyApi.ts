/**
 * Client for the assembly APIs (H-08-T07), under `/api/v1/o/<org>/inventory/…`: bills of
 * materials (versions, lines, activate / archive / new version), the cost roll-up preview, the
 * max-buildable indicator and assembly builds (draft, post, unbuild). Every call resolves (never
 * throws on an HTTP error). Quantities and costs are decimal strings in the item's base unit.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { StockRefusal } from "./api";
import type { TrackingValue } from "./trackingApi";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

function query(params: Record<string, string | number | undefined>): string {
  const pairs = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
  return pairs.length ? `?${new URLSearchParams(pairs.map(([k, v]) => [k, String(v)]))}` : "";
}

export type TrackingMode = "none" | "batch" | "serial";
export type BomStatus = "draft" | "active" | "archived";
export type BuildStatus = "draft" | "posted" | "reversed";

export interface AssemblyItemRef {
  id: string;
  code: string;
  name: string;
  sku: string | null;
  base_unit: string | null;
  tracking_mode?: TrackingMode;
}

export interface AssemblyLocationRef {
  id: string;
  code: string;
  name: string;
}

export interface AccountRef {
  id: string;
  code: string;
  name: string;
}

export interface BomLineRow {
  id: string;
  position: number;
  component: AssemblyItemRef;
  qty: string;
  scrap_pct: string;
  gross_qty: string;
  notes: string;
}

/** A bill of materials version (`bom_body`); the list leaves `lines` out. */
export interface Bom {
  id: string;
  item: AssemblyItemRef;
  version: number;
  effective_from: string;
  status: BomStatus;
  notes: string;
  labour_cost: string;
  absorption_account: AccountRef | null;
  builds: number;
  lines?: BomLineRow[];
}

export interface BomLineInput {
  component: string;
  qty: string;
  scrap_pct?: string;
  notes?: string;
}

export interface BomInput {
  item?: string;
  effective_from?: string;
  notes?: string;
  labour_cost?: string;
  absorption_account?: string | null;
  lines?: BomLineInput[];
}

export interface RollUpLine {
  component: AssemblyItemRef;
  qty: string;
  scrap_pct: string;
  needed: string;
  unit_cost: string;
  cost: string;
}

export interface RollUp {
  bom: string;
  location: AssemblyLocationRef | null;
  quantity: string;
  lines: RollUpLine[];
  components: string;
  labour: string;
  total: string;
  unit_cost: string;
}

export interface MaxBuildableRow {
  component: AssemblyItemRef;
  on_hand: string;
  gross_qty: string;
  can_build: string | null;
  backorder_allowed: boolean;
}

export interface MaxBuildable {
  bom: string;
  location: AssemblyLocationRef | null;
  /** Whole units, or null when every component may be back-ordered (no limit). */
  quantity: string | null;
  limiting: AssemblyItemRef | null;
  components: MaxBuildableRow[];
}

export interface BuildLine {
  id: string;
  position: number;
  component: AssemblyItemRef;
  qty_per_unit: string;
  scrap_pct: string;
  needed: string;
  on_hand: string;
  tracking: TrackingValue;
  unit_cost: string;
  total_cost: string;
}

export interface JournalRef {
  id: string;
  number: string;
  url: string | null;
}

export interface Build {
  id: string;
  number: string;
  status: BuildStatus;
  date: string;
  reference: string;
  notes: string;
  version: number;
  item: AssemblyItemRef;
  bom: { id: string; version: number };
  location: AssemblyLocationRef;
  quantity: string;
  tracking: TrackingValue;
  labour_amount: string;
  absorption_account: AccountRef | null;
  components_cost: string;
  total_cost: string;
  unit_cost: string;
  journal: JournalRef | null;
  labour_journal: JournalRef | null;
  posted_at: string | null;
  posted_by: string | null;
  reversed_at: string | null;
  reversed_by: string | null;
  reversal_reason: string;
  reversal_date: string | null;
  lines: BuildLine[];
  movements_url: string;
}

export interface BuildInput {
  item?: string;
  bom?: string | null;
  quantity?: string;
  location?: string;
  date?: string;
  labour_amount?: string;
  absorption_account?: string | null;
  tracking?: TrackingValue | null;
  lines?: { component: string; tracking: TrackingValue | null }[];
  reference?: string;
  notes?: string;
  version?: number;
}

export interface Shortage {
  component: AssemblyItemRef;
  on_hand: string;
  needed: string;
}

/** A refusal; a 409 on posting a build lists the short components. */
export interface BuildRefusal extends StockRefusal {
  shortages?: Shortage[];
}

export const assemblyApi = {
  boms: (
    org: string,
    filter: { item?: string; status?: BomStatus } = {},
  ): Promise<ApiResult<{ results: Bom[] }>> => apiRequest(`${inv(org)}/boms${query(filter)}`),
  bom: (org: string, id: string): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}`),
  createBom: (org: string, body: BomInput): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms`, { method: "POST", body }),
  updateBom: (org: string, id: string, body: BomInput): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}`, { method: "PATCH", body }),
  deleteBom: (org: string, id: string): Promise<ApiResult<StockRefusal | null>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}`, { method: "DELETE" }),
  activate: (org: string, id: string): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}/activate`, { method: "POST", body: {} }),
  archive: (org: string, id: string): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}/archive`, { method: "POST", body: {} }),
  newVersion: (
    org: string,
    id: string,
    effectiveFrom?: string,
  ): Promise<ApiResult<Bom & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}/new-version`, {
      method: "POST",
      body: effectiveFrom ? { effective_from: effectiveFrom } : {},
    }),
  rollUp: (
    org: string,
    id: string,
    params: { location?: string; quantity?: string; date?: string } = {},
  ): Promise<ApiResult<RollUp & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}/roll-up${query(params)}`),
  maxBuildable: (
    org: string,
    id: string,
    location?: string,
  ): Promise<ApiResult<MaxBuildable & StockRefusal>> =>
    apiRequest(`${inv(org)}/boms/${enc(id)}/max-buildable${query({ location })}`),
  builds: (
    org: string,
    filter: { item?: string; status?: BuildStatus; q?: string } = {},
  ): Promise<ApiResult<{ results: Build[]; counts: Record<BuildStatus, number> }>> =>
    apiRequest(`${inv(org)}/builds${query(filter)}`),
  createBuild: (org: string, body: BuildInput): Promise<ApiResult<Build & BuildRefusal>> =>
    apiRequest(`${inv(org)}/builds`, { method: "POST", body }),
  updateBuild: (
    org: string,
    id: string,
    body: BuildInput,
  ): Promise<ApiResult<Build & BuildRefusal>> =>
    apiRequest(`${inv(org)}/builds/${enc(id)}`, { method: "PATCH", body }),
  deleteBuild: (org: string, id: string): Promise<ApiResult<StockRefusal | null>> =>
    apiRequest(`${inv(org)}/builds/${enc(id)}`, { method: "DELETE" }),
  postBuild: (org: string, id: string): Promise<ApiResult<Build & BuildRefusal>> =>
    apiRequest(`${inv(org)}/builds/${enc(id)}/post`, { method: "POST", body: {} }),
  unbuild: (
    org: string,
    id: string,
    body: { reason: string; date?: string },
  ): Promise<ApiResult<Build & BuildRefusal>> =>
    apiRequest(`${inv(org)}/builds/${enc(id)}/unbuild`, { method: "POST", body }),
};
