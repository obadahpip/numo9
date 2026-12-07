/**
 * Xero importer API client (T-01): `/api/v1/o/<org>/imports/xero/…` — batches, file upload with
 * its check (type, encoding, date format, preview), file corrections, column mapping, parsing,
 * mapping decisions and the dry run.
 */
import { apiRequest } from "@/auth/client";

export const EXPORT_TYPES = [
  "chart_of_accounts",
  "contacts",
  "items",
  "sales_invoices",
  "bills",
  "manual_journals",
  "account_transactions",
  "fixed_assets",
  "trial_balance",
  "aged_receivables",
  "aged_payables",
  "tax_rates",
] as const;
export type ExportType = (typeof EXPORT_TYPES)[number] | "unknown";
export type DateFormat = "dmy" | "mdy" | "ymd" | "text";
export type BatchStatus =
  "draft" | "checked" | "mapped" | "dry_run" | "importing" | "imported" | "finalised" | "undone";

export interface Detection {
  export_type: ExportType;
  score: number;
  columns: Record<string, string>;
  missing: string[];
  suggestions: { export_type: ExportType; score: number; missing: string[] }[];
}

export interface FileCheck {
  detection?: Detection;
  dates?: { format: DateFormat; row: number | null; value: string; ambiguous: boolean } | null;
  format?: "csv" | "xlsx";
  encoding?: string;
  bom?: boolean;
  delimiter?: string;
  sheets?: string[];
  sheet?: string;
  header_row?: number;
  title_rows?: string[];
  headers?: string[];
  row_count?: number;
  preview?: { row: number; cells: Record<string, string> }[];
  error?: { code: string; detail: string };
}

export interface ImportFile {
  id: string;
  name: string;
  size: number;
  mime: string;
  export_type: ExportType;
  encoding: string;
  delimiter: string;
  sheet: string;
  header_row: number | null;
  date_format: DateFormat | "";
  row_count: number;
  columns: Record<string, string>;
  status: "uploaded" | "parsing" | "parsed" | "failed";
  row_stats: Record<string, number>;
  check?: FileCheck;
}

export interface Batch {
  id: string;
  source: "xero";
  kind: "conversion" | "history";
  conversion_date: string;
  status: BatchStatus;
  stats: Record<string, unknown>;
  created_at: string;
  files?: ImportFile[];
}

export interface ColumnSuggestion {
  header: string;
  field: string;
  confidence: "profile" | "saved" | "exact" | "similar" | "none";
  samples: string[];
}

export interface ColumnsProposal {
  file: ImportFile;
  export_type: ExportType;
  profile: string;
  columns: ColumnSuggestion[];
  fields: { key: string; label: string; required: boolean }[];
  export_types: { key: ExportType; label: string }[];
}

export interface Refusal {
  code: string;
  detail: string;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/imports/xero/batches`;
const batchUrl = (org: string, batch: string) => `${base(org)}/${batch}`;
const fileUrl = (org: string, batch: string, file: string) =>
  `${batchUrl(org, batch)}/files/${file}`;

export const xeroImportApi = {
  batches: (org: string) => apiRequest<{ results: Batch[] }>(base(org)),
  start: (org: string, conversionDate: string) =>
    apiRequest<Batch | Refusal>(base(org), {
      method: "POST",
      body: { conversion_date: conversionDate },
    }),
  batch: (org: string, batch: string) => apiRequest<Batch>(batchUrl(org, batch)),
  upload: (org: string, batch: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest<{ files: ImportFile[] } | Refusal>(`${batchUrl(org, batch)}/files`, {
      method: "POST",
      body: form,
    });
  },
  changeFile: (
    org: string,
    batch: string,
    file: string,
    changes: { export_type?: ExportType; date_format?: DateFormat },
  ) => apiRequest<ImportFile>(fileUrl(org, batch, file), { method: "PATCH", body: changes }),
  columns: (org: string, batch: string, file: string, exportType?: ExportType) =>
    apiRequest<ColumnsProposal>(
      `${fileUrl(org, batch, file)}/columns${exportType ? `?export_type=${exportType}` : ""}`,
    ),
  confirmColumns: (
    org: string,
    batch: string,
    file: string,
    body: { columns: Record<string, string>; export_type?: ExportType; save_as?: string },
  ) =>
    apiRequest<ImportFile | (Refusal & { errors?: { message: string }[] })>(
      `${fileUrl(org, batch, file)}/columns`,
      { method: "PUT", body },
    ),
};
