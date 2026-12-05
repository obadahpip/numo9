/**
 * Client for the sheets API (L-01-T13), under `/api/v1/o/<org>/sheets…`. Every call resolves
 * (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { Cells, StoredCell } from "./engine/cells";
import type { JsonValue } from "./engine/values";

export interface TabSummary {
  id: string;
  name: string;
  position: number;
  frozen_rows: number;
  frozen_cols: number;
  col_widths: Record<string, number>;
}

export interface Workbook {
  id: string;
  name: string;
  period_start: string | null;
  period_end: string | null;
  tags: string[];
  template_origin: string;
  version: number;
  read_only: boolean;
  updated_at: string;
  updated_by: string | null;
  url: string;
  tabs: TabSummary[];
  /** The period lock that makes the sheet read-only for this person (L-03-T06). */
  lock?: PeriodLock | null;
  /** Prepared by / Reviewed by (L-03-T05). */
  signoffs?: Signoffs;
}

export interface PeriodLock {
  kind: "lock" | "closed";
  date?: string;
  message: string;
}

export interface Signoff {
  by: string;
  at: string;
}

export interface Signoffs {
  prepared: Signoff | null;
  reviewed: Signoff | null;
}

export interface TabData extends TabSummary {
  version: number;
  cells: Cells;
  /** Formula cells' values computed by the server for the whole workbook (authoritative). */
  values: Record<string, JsonValue>;
  /** The ledger version the values were computed at (L-02-T09). */
  ledger_version?: string | null;
}

export interface RefreshAnswer {
  ledger_version: string | null;
  refreshed_at: string;
  ledger_cells: number;
  tabs: { id: string; values: Record<string, JsonValue> }[];
}

export interface PatchChange {
  cell: string;
  /** The cell's complete new stored form; null clears it. */
  set: StoredCell | null;
  /** "Keep mine": overwrite a cell someone else changed. */
  force?: boolean;
}

export interface PatchConflict {
  cell: string;
  theirs: StoredCell | null;
  by: string;
  at: string;
}

export interface PatchAnswer {
  version: number;
  applied: string[];
  conflicts: PatchConflict[];
  /** Cells others changed since the base version (their stored form; null = cleared). */
  remote: Record<string, StoredCell | null>;
  values: Record<string, JsonValue>;
  /** The save cleared the workbook's sign-offs (L-03-T05). */
  signoffs_cleared?: boolean;
}

export interface Refusal {
  code?: string;
  detail?: string;
  problems?: { cell: string; code: string; message: string }[];
  [field: string]: unknown;
}

export interface TemplateSummary {
  id: string;
  name: string;
  description: string;
  category: string;
  scope: "builtin" | "practice" | "organisation";
  owner: string;
  version: { id: string; number: number; published_at: string; notes: string };
  tabs: string[];
  /** First rows × columns of the first tab, as text (gallery thumbnail). */
  preview: string[][];
}

export interface InstantiateInput {
  period_start: string;
  period_end: string;
  book: "accounting" | "tax" | "both";
  name?: string;
}

export interface SheetVersion {
  id: string;
  number: number;
  reason: "save_point" | "prepared" | "reviewed" | "created";
  note: string;
  by: string | null;
  at: string;
  tabs: string[];
}

export interface ImportReport {
  unsupported: {
    tab: string;
    cell: string;
    formula: string;
    reason: string;
    functions: string[];
  }[];
  truncated: string[];
}

export interface WorkbookInput {
  name?: string;
  period_start?: string | null;
  period_end?: string | null;
  tags?: string[];
}

export interface TabInput {
  name?: string;
  position?: number;
  frozen_rows?: number;
  frozen_cols?: number;
  col_widths?: Record<string, number>;
}

export interface WorkbookFilters {
  q?: string;
  period?: string;
  tag?: string;
  template?: string;
}

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/sheets`;
const tab = (org: string, id: string, tabId: string) =>
  `${base(org)}/${enc(id)}/tabs/${enc(tabId)}`;
const query = (params: object) => {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== "");
  return entries.length ? `?${new URLSearchParams(entries as [string, string][])}` : "";
};

export const sheetsApi = {
  list: (
    org: string,
    filters: WorkbookFilters = {},
  ): Promise<
    ApiResult<{ results: Workbook[]; count: number; tags: string[]; templates: string[] }>
  > => apiRequest(`${base(org)}${query(filters)}`),
  create: (org: string, body: WorkbookInput): Promise<ApiResult<Workbook & Refusal>> =>
    apiRequest(base(org), { method: "POST", body }),
  get: (org: string, id: string): Promise<ApiResult<Workbook>> =>
    apiRequest(`${base(org)}/${enc(id)}`),
  update: (org: string, id: string, body: WorkbookInput): Promise<ApiResult<Workbook & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "PATCH", body }),
  remove: (org: string, id: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "DELETE" }),
  addTab: (org: string, id: string, name: string): Promise<ApiResult<TabSummary & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/tabs`, { method: "POST", body: { name } }),
  tab: (org: string, id: string, tabId: string): Promise<ApiResult<TabData>> =>
    apiRequest(tab(org, id, tabId)),
  updateTab: (
    org: string,
    id: string,
    tabId: string,
    body: TabInput,
  ): Promise<ApiResult<TabSummary & Refusal>> =>
    apiRequest(tab(org, id, tabId), { method: "PATCH", body }),
  removeTab: (org: string, id: string, tabId: string): Promise<ApiResult<Refusal>> =>
    apiRequest(tab(org, id, tabId), { method: "DELETE" }),
  patch: (
    org: string,
    id: string,
    tabId: string,
    baseVersion: number,
    changes: PatchChange[],
  ): Promise<ApiResult<PatchAnswer & Refusal>> =>
    apiRequest(`${tab(org, id, tabId)}/patch`, {
      method: "POST",
      body: { base_version: baseVersion, changes },
    }),
  /** A new sheet from an Excel file (L-04): the workbook and the import report. */
  importFile: (
    org: string,
    file: File,
  ): Promise<ApiResult<Workbook & Refusal & { report: ImportReport }>> => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest(`${base(org)}/import`, { method: "POST", body: form });
  },
  /** The workbook as an Excel file (L-04-T03). */
  exportUrl: (org: string, id: string): string => `${base(org)}/${enc(id)}/export`,
  /** The templates this organisation may use (L-03). */
  templates: (org: string): Promise<ApiResult<{ results: TemplateSummary[]; count: number }>> =>
    apiRequest(`${base(org)}/templates`),
  instantiate: (
    org: string,
    versionId: string,
    body: InstantiateInput,
  ): Promise<ApiResult<Workbook & Refusal & { unresolved: string[] }>> =>
    apiRequest(`${base(org)}/templates/${enc(versionId)}/instantiate`, { method: "POST", body }),
  /** The version timeline, newest first (L-03-T04). */
  versions: (org: string, id: string): Promise<ApiResult<{ results: SheetVersion[] }>> =>
    apiRequest(`${base(org)}/${enc(id)}/versions`),
  savePoint: (org: string, id: string, note: string): Promise<ApiResult<SheetVersion & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/versions`, { method: "POST", body: { note } }),
  restore: (org: string, id: string, versionId: string): Promise<ApiResult<Workbook & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/versions/${enc(versionId)}/restore`, { method: "POST" }),
  /** Prepared by / Reviewed by (L-03-T05). */
  signOff: (
    org: string,
    id: string,
    role: "prepared" | "reviewed",
  ): Promise<ApiResult<Workbook & Refusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/signoff`, { method: "POST", body: { role } }),
  /** Refresh all (L-02-T05): every tab recalculated with live ledger values. */
  refresh: (org: string, id: string): Promise<ApiResult<RefreshAnswer>> =>
    apiRequest(`${base(org)}/${enc(id)}/refresh`, { method: "POST" }),
  /** Whether the ledger changed since `version` (L-02-T09). */
  ledgerStatus: (
    org: string,
    id: string,
    version: string,
  ): Promise<ApiResult<{ ledger_version: string | null; stale: boolean }>> =>
    apiRequest(`${base(org)}/${enc(id)}/ledger-status${query({ version })}`),
  changes: (
    org: string,
    id: string,
    tabId: string,
    since: number,
  ): Promise<
    ApiResult<{
      version: number;
      cells: Record<string, StoredCell | null>;
      values: Record<string, JsonValue>;
    }>
  > => apiRequest(`${tab(org, id, tabId)}/changes${query({ since: String(since) })}`),
};

/** The first readable message of a refusal. */
export function refusalMessage(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  const refusal = body as Refusal;
  if (typeof refusal.detail === "string") return refusal.detail;
  for (const value of Object.values(refusal)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}
