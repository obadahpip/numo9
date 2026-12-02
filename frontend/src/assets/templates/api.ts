/**
 * Client for the depreciation template API (I-04-T08), under
 * `/api/v1/o/<org>/assets/templates`. Every call resolves (never throws on an HTTP error). Shapes
 * mirror `backend/numo9/assets/template_api.py`; amounts and rates are strings with two decimals.
 */
import { apiRequest, formCsrfToken, type ApiResult } from "@/auth/client";

export type TemplateStatus = "draft" | "published" | "superseded";
export type TemplateLevel = "organisation" | "practice";
export type SelfTestStatus = "passed" | "failed" | "missing" | "no_row" | "";

export interface TemplateRowData {
  row: number | null;
  category: string;
  label: string;
  book_method: "sl" | "db";
  rate: string | null;
  life_months: number | null;
  convention: "full_month" | "half_month";
  residual_pct: string;
  cca_class_no: string;
  half_year_rule: boolean | null;
}

export interface SelfTestLine {
  year: number;
  period_start: string;
  period_end: string;
  expected_charge: string;
  computed_charge: string;
  charge_difference: string;
  expected_nbv: string;
  computed_nbv: string;
  nbv_difference: string;
  ok: boolean;
}

export interface SelfTest {
  status: SelfTestStatus;
  ok?: boolean;
  message: string;
  category?: string;
  method?: string;
  lines?: SelfTestLine[];
}

export interface TemplateVersion {
  id: string;
  number: number;
  label: string;
  tax_year: number;
  status: TemplateStatus;
  status_label: string;
  level: TemplateLevel;
  level_label: string;
  owner: string;
  source_filename: string;
  created_at: string;
  created_by: { name: string } | null;
  published_at: string | null;
  published_by: { name: string } | null;
  superseded_at: string | null;
  self_test: SelfTest;
  active: boolean;
}

export interface TemplateDetail extends TemplateVersion {
  rows: TemplateRowData[];
  example: {
    category: string;
    cost: string;
    in_service_date: string;
    fiscal_year_end: string;
    years: { year: number; charge: string; closing_nbv: string }[];
  } | null;
  mapping: { classes?: Record<string, string>; example?: Record<string, string> };
}

export interface ActiveYear {
  tax_year: number;
  organisation: string | null;
  practice: string | null;
}

export interface TemplateList {
  results: TemplateVersion[];
  active: ActiveYear[];
  practice: { id: string; name: string } | null;
  can_manage: boolean;
  can_manage_practice: boolean;
}

export interface ImportField {
  key: string;
  label: string;
  required: boolean;
}

export interface CellError {
  sheet: "classes" | "example";
  row: number;
  column: string;
  field: string;
  code: string;
  message: string;
  value: string;
}

export interface ValidationReport {
  ok: boolean;
  publishable: boolean;
  tax_year: number;
  filename: string;
  headers: string[];
  columns: Record<string, string>;
  fields: ImportField[];
  example_headers: string[];
  example_columns: Record<string, string>;
  example_fields: ImportField[];
  row_count: number;
  rows: TemplateRowData[];
  errors: CellError[];
  problems: { sheet: string; code: string; message: string }[];
  example: TemplateDetail["example"];
  self_test: SelfTest;
}

export interface CompareRow {
  category: string;
  left: TemplateRowData | null;
  right: TemplateRowData | null;
  changed: string[];
  status: "same" | "changed" | "added" | "removed";
}

export interface Comparison {
  left: TemplateVersion;
  right: TemplateVersion;
  rows: CompareRow[];
}

export interface ApplyLine {
  asset_id: string;
  number: string;
  name: string;
  asset_type: string;
  category: string;
  before: Record<string, string | number | null>;
  after: Record<string, string | number | null>;
  changed: string[];
}

export interface Refusal {
  code?: string;
  detail?: string;
  self_test?: SelfTest;
}

export interface UploadInput {
  file: File;
  example?: File | null;
  taxYear: number;
  scope: TemplateLevel;
  columns?: Record<string, string>;
  exampleColumns?: Record<string, string>;
}

export const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/assets/templates`;

export function uploadForm(input: UploadInput): FormData {
  const form = new FormData();
  form.set("file", input.file);
  if (input.example) form.set("example", input.example);
  form.set("tax_year", String(input.taxYear));
  form.set("scope", input.scope);
  if (input.columns) form.set("columns", JSON.stringify(input.columns));
  if (input.exampleColumns) form.set("example_columns", JSON.stringify(input.exampleColumns));
  return form;
}

export const templatesApi = {
  list: (org: string): Promise<ApiResult<TemplateList>> => apiRequest(base(org)),
  get: (org: string, id: string): Promise<ApiResult<TemplateDetail>> =>
    apiRequest(`${base(org)}/${id}`),
  validate: (
    org: string,
    input: UploadInput,
  ): Promise<ApiResult<ValidationReport & Record<string, unknown>>> =>
    apiRequest(`${base(org)}/validate`, { method: "POST", body: uploadForm(input) }),
  save: (
    org: string,
    input: UploadInput,
  ): Promise<ApiResult<(TemplateDetail | ValidationReport) & Record<string, unknown>>> =>
    apiRequest(base(org), { method: "POST", body: uploadForm(input) }),
  publish: (org: string, id: string): Promise<ApiResult<TemplateDetail & Refusal>> =>
    apiRequest(`${base(org)}/${id}/publish`, { method: "POST" }),
  compare: (org: string, id: string, other: string): Promise<ApiResult<Comparison>> =>
    apiRequest(`${base(org)}/${id}/compare?with=${encodeURIComponent(other)}`),
  applyPreview: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ count: number; lines: ApplyLine[] } & Refusal>> =>
    apiRequest(`${base(org)}/${id}/apply-preview`),
  apply: (
    org: string,
    id: string,
    assetIds: string[],
  ): Promise<ApiResult<{ job: { id: string; status: string } } & Refusal>> =>
    apiRequest(`${base(org)}/${id}/apply`, { method: "POST", body: { asset_ids: assetIds } }),
  /** The file's errors as an XLSX (a blob URL to download; `null` when it can't be fetched).
   * Revoke it with `URL.revokeObjectURL` when done. */
  errorsXlsx: async (org: string, input: UploadInput): Promise<string | null> => {
    try {
      const response = await fetch(`${base(org)}/validate/errors.xlsx`, {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRFToken": await formCsrfToken() },
        body: uploadForm(input),
      });
      if (!response.ok) return null;
      return URL.createObjectURL(await response.blob());
    } catch {
      return null;
    }
  },
};

export const templatesUrl = (org: string) =>
  `/o/${encodeURIComponent(org)}/accounting/fixed-assets/templates`;
export const templateImportUrl = (org: string) => `${templatesUrl(org)}/import`;

/** The first message of a DRF error body (`{field: [message]}` or `{detail}`). */
export function firstMessage(body: unknown): string {
  if (!body || typeof body !== "object") return "";
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  for (const value of Object.values(record)) {
    if (typeof value === "string") return value;
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return "";
}
