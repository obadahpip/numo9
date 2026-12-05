/**
 * Client for the GIFI & T2 export API (G-07-T08), under `/api/v1/o/<org>/tax/gifi/`. Every call
 * resolves (never throws on an HTTP error). Shapes mirror `backend/numo9/tax/gifi_api.py`;
 * amounts are strings with two decimals (negative with a leading minus).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type MappingSource = "mapping" | "account" | "inherited" | "none";

export interface GifiRef {
  code: string;
  description: string;
}

export interface Suggestion extends GifiRef {
  rule: "template" | "keyword" | "type";
}

export interface MappedAccount {
  id: string;
  code: string;
  name: string;
  type: "asset" | "liability" | "equity" | "revenue" | "expense";
  subtype: string;
  status: "active" | "archived";
  parent: string | null;
  gifi: GifiRef | null;
  source: MappingSource;
  effective_from: string | null;
  inherited_from: { id: string; code: string } | null;
  suggestion: Suggestion | null;
  amount: string;
  blocks_export: boolean;
}

export interface Mappings {
  date: string;
  unmapped_count: number;
  blocker_count: number;
  accounts: MappedAccount[];
}

export interface MapResult {
  account: string;
  ok: boolean;
  gifi?: string;
  effective_from?: string | null;
  error?: { code: string; detail: string };
}

export interface MapResponse {
  results: MapResult[];
  unmapped_count: number;
}

export interface GifiSection {
  schedule: 100 | 125;
  section: string;
  label: string;
  codes: GifiRef[];
}

export interface ExportLine {
  code: string;
  description: string;
  amount: string;
  total: boolean;
  accounts: { id: string; code: string; name: string; amount: string }[];
}

export interface Blocker {
  account: string;
  code: string;
  name: string;
  reason: "unmapped" | "invalid";
  gifi: string | null;
  amount: string;
  detail: string;
}

export interface TieOutRow {
  key: "assets" | "liabilities" | "equity" | "net_income";
  label: string;
  tax_book: string;
  export: string;
  difference: string;
}

export interface Schedule141 {
  year_end: string;
  saved: boolean;
  practice: string;
  values: Record<string, string | boolean>;
  rows: { part: string; key: string; question: string; answer: string }[];
}

export interface ExportPreview {
  year: { start: string; end: string };
  ready: boolean;
  checks: { no_blockers: boolean; balance_sheet_balances: boolean; ties_to_tax_book: boolean };
  blockers: Blocker[];
  schedules: { "100": ExportLine[]; "125": ExportLine[] };
  tie_out: TieOutRow[];
  tax_trial_balance: {
    as_of: string;
    total_debit: string;
    total_credit: string;
    balanced: boolean;
  };
  schedule_141: Schedule141;
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/tax/gifi`;
const query = (values: Record<string, string | undefined>) => {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) if (value) params.set(key, value);
  const text = params.toString();
  return text ? `?${text}` : "";
};

export const gifiApi = {
  mappings: (
    org: string,
    options: { date?: string; unmapped?: boolean } = {},
  ): Promise<ApiResult<Mappings & Refusal>> =>
    apiRequest(
      `${base(org)}/mappings${query({ date: options.date, unmapped: options.unmapped ? "1" : undefined })}`,
    ),
  map: (
    org: string,
    body: { effective_from: string | null; items: { account: string; gifi: string }[] },
  ): Promise<ApiResult<MapResponse & Refusal>> =>
    apiRequest(`${base(org)}/mappings`, { method: "POST", body }),
  codes: (
    org: string,
    options: { q?: string; type?: string } = {},
  ): Promise<ApiResult<{ sections: GifiSection[] } & Refusal>> =>
    apiRequest(`${base(org)}/codes${query(options)}`),
  preview: (org: string, yearEnd?: string): Promise<ApiResult<ExportPreview & Refusal>> =>
    apiRequest(`${base(org)}/export${query({ year_end: yearEnd })}`),
  schedule141: (org: string, yearEnd?: string): Promise<ApiResult<Schedule141 & Refusal>> =>
    apiRequest(`${base(org)}/schedule-141${query({ year_end: yearEnd })}`),
  saveSchedule141: (
    org: string,
    yearEnd: string,
    values: Record<string, string | boolean>,
  ): Promise<ApiResult<Schedule141 & Refusal>> =>
    apiRequest(`${base(org)}/schedule-141${query({ year_end: yearEnd })}`, {
      method: "PUT",
      body: values,
    }),
};

/** The download URL of the CSV or the GIFI flat file (409 while the export is blocked). */
export function exportFileUrl(org: string, file: "csv" | "gfi", yearEnd: string): string {
  return `${base(org)}/export/${file}${query({ year_end: yearEnd })}`;
}

export const gifiUrl = (org: string) => `/o/${org}/tax/gifi`;
