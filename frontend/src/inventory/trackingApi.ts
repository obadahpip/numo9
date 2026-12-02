/**
 * Client for the batch / serial APIs (H-06-T10), under `/api/v1/o/<org>/inventory/…`: batches,
 * the first-expiry-first-out suggestion, serial numbers, traces, batch settings and the tracking
 * chosen for another module's document line. Every call resolves (never throws on an HTTP
 * error). Quantities are decimal strings in the item's base unit.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { StockRefusal } from "./api";

const enc = encodeURIComponent;
const inv = (org: string) => `/api/v1/o/${enc(org)}/inventory`;

function query(params: Record<string, string | number | undefined>): string {
  const pairs = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
  return pairs.length ? `?${new URLSearchParams(pairs.map(([k, v]) => [k, String(v)]))}` : "";
}

/** A batch picked on a movement line (receipts give dates for a new batch). */
export interface BatchPickInput {
  number: string;
  qty: string;
  mfg_date?: string | null;
  expiry_date?: string | null;
}

/** The batches or serial numbers of a line (`Tracking` in numo9/inventory/tracking.py). */
export interface TrackingValue {
  batches?: BatchPickInput[];
  serials?: string[];
}

export type ExpiryState = "ok" | "soon" | "expired";
export type SerialStatus = "in_stock" | "issued" | "scrapped";

export interface LocationRef {
  id: string;
  code: string;
  name: string;
}

export interface TrackedItemRef {
  id: string;
  code: string;
  name: string;
  sku: string | null;
  base_unit: string | null;
  tracking_mode: "none" | "batch" | "serial";
}

export interface BatchRow {
  id: string;
  number: string;
  item: TrackedItemRef;
  mfg_date: string | null;
  expiry_date: string | null;
  expiry_state: ExpiryState;
  on_hand: string;
  levels: { location: LocationRef; qty: string }[];
}

export interface SerialRow {
  id: string;
  number: string;
  item: TrackedItemRef;
  status: SerialStatus;
  location: LocationRef | null;
  last_movement?: { id: string; date: string; type: string } | null;
}

export interface SuggestionRow {
  batch: { id: string; number: string; mfg_date: string | null; expiry_date: string | null };
  available: string;
  take: string;
  expiry_state: ExpiryState;
}

export interface Suggestion {
  item: string;
  location: LocationRef;
  qty: string;
  date: string;
  rows: SuggestionRow[];
  expired: SuggestionRow[];
  shortfall: string;
  expired_policy: "warn" | "block";
}

export interface TraceRow {
  movement: string;
  date: string;
  type: string;
  qty: string;
  location: LocationRef | null;
  to_location: LocationRef | null;
  source: { type: string; id: string; label: string; url: string | null } | null;
  contact: { id: string; name: string } | null;
  is_reversal: boolean;
  reversed: boolean;
  direction: "backward" | "forward";
}

export interface ContactTotal {
  id: string;
  name: string;
  qty: string;
}

export interface Trace {
  kind: "batch" | "serial";
  batch?: BatchRow;
  serial?: SerialRow;
  received?: string;
  origin?: TraceRow | null;
  chain: TraceRow[];
  backward: TraceRow[];
  forward: TraceRow[];
  suppliers: ContactTotal[];
  customers: ContactTotal[];
}

export interface TrackingSettings {
  expired_policy: "warn" | "block";
  expiry_alert_days: number;
  soon_days: number;
}

export interface Page<T> {
  count: number;
  results: T[];
}

export const trackingApi = {
  batches: (
    org: string,
    params: {
      item?: string;
      location?: string;
      q?: string;
      state?: "expired" | "soon";
      in_stock?: boolean;
      limit?: number;
    } = {},
  ): Promise<ApiResult<Page<BatchRow>>> =>
    apiRequest(
      `${inv(org)}/batches${query({ ...params, in_stock: params.in_stock ? "1" : undefined })}`,
    ),
  batch: (org: string, id: string): Promise<ApiResult<BatchRow>> =>
    apiRequest(`${inv(org)}/batches/${enc(id)}`),
  batchTrace: (org: string, id: string): Promise<ApiResult<Trace>> =>
    apiRequest(`${inv(org)}/batches/${enc(id)}/trace`),
  suggest: (
    org: string,
    params: { item: string; location: string; qty: string; date?: string },
  ): Promise<ApiResult<Suggestion | StockRefusal>> =>
    apiRequest(`${inv(org)}/batches/suggest${query(params)}`),
  serials: (
    org: string,
    params: {
      item?: string;
      status?: SerialStatus;
      location?: string;
      q?: string;
      limit?: number;
    } = {},
  ): Promise<ApiResult<Page<SerialRow>>> => apiRequest(`${inv(org)}/serials${query(params)}`),
  serial: (org: string, id: string): Promise<ApiResult<SerialRow>> =>
    apiRequest(`${inv(org)}/serials/${enc(id)}`),
  serialTrace: (org: string, id: string): Promise<ApiResult<Trace>> =>
    apiRequest(`${inv(org)}/serials/${enc(id)}/trace`),
  settings: (org: string): Promise<ApiResult<TrackingSettings>> =>
    apiRequest(`${inv(org)}/tracking-settings`),
  saveSettings: (
    org: string,
    body: Partial<Pick<TrackingSettings, "expired_policy" | "expiry_alert_days">>,
  ): Promise<ApiResult<TrackingSettings | StockRefusal>> =>
    apiRequest(`${inv(org)}/tracking-settings`, { method: "PUT", body }),
};
