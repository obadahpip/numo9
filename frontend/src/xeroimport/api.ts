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
/** Files that don't come from Xero (T-01-T43: the payroll system's year-to-date): optional. */
export const OTHER_TYPES = ["payroll_ytd"] as const;
export type ExportType = (typeof EXPORT_TYPES)[number] | (typeof OTHER_TYPES)[number] | "unknown";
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

export type DecisionKind = "account" | "tax" | "gifi" | "contact" | "item" | "asset" | "column";
export type DecisionState = "pending" | "accepted" | "changed" | "skipped";

export interface Decision {
  id: string;
  kind: DecisionKind;
  source_key: string;
  suggestion: Record<string, unknown>;
  reason: string;
  decision: DecisionState;
  final: Record<string, unknown>;
  one_by_one: boolean;
  decided_by: string | null;
  decided_at: string | null;
}

export interface DecisionPage {
  count: number;
  counts: Record<DecisionState, number>;
  offset: number;
  limit: number;
  next_offset: number | null;
  prev_offset: number | null;
  results: Decision[];
  stats: Record<string, unknown>;
}

export interface DecisionChange {
  action: "accepted" | "changed" | "skipped";
  ids?: string[];
  kind?: DecisionKind;
  all_pending?: boolean;
  final?: Record<string, unknown>;
}

export type RowAction = "create" | "update" | "skip" | "reject";

export interface DryRunReport {
  ran_at: string;
  counts: Record<RowAction, number>;
  by_type: { name: string; counts: Record<RowAction, number>; planned: boolean }[];
  totals: Record<string, string>;
  projected_tb: { debit: string; credit: string; difference: string };
  can_import: boolean;
}

export interface ReportRow {
  file: string;
  row: number;
  export_type: ExportType;
  record: string;
  action: RowAction;
  reason: string;
}

export interface TieoutRow {
  xero_code: string;
  name: string;
  numo9_codes: string[];
  xero: string;
  numo9: string;
  difference: string;
}

export interface TieoutDate {
  date: string;
  kind: "conversion" | "month_end";
  rows: TieoutRow[];
  difference: string;
}

export interface TieoutRanked {
  kind: "account" | "receivables" | "payables";
  key: string;
  name: string;
  first_date: string;
  difference: string;
}

export interface Tieout {
  ran_at: string;
  conversion_date: string;
  dates: TieoutDate[];
  subledgers: {
    date: string;
    side: "receivables" | "payables";
    contact: string;
    aging: string;
    control: string;
    difference: string;
  }[];
  ranking: TieoutRanked[];
  difference: string;
}

export interface TieoutDrill {
  code: string;
  date: string;
  since: string | null;
  xero_rows: { file: string; row: number; account: string; debit: string; credit: string }[];
  numo9_lines: {
    date: string;
    journal: number | null;
    entry: string;
    account: string;
    narration: string;
    source_type: string;
    description: string;
    debit: string;
    credit: string;
  }[];
  explanation: string;
}

export interface ImportState {
  status: BatchStatus;
  done: string[];
  counts?: Record<RowAction, number>;
  error?: { loader: string; detail: string };
}

export interface ImportException {
  key: string;
  rule: string;
  rule_name: string;
  severity: "critical" | "warning" | "info";
  subject: string;
  amount: string | null;
  explanation: string;
  can_fix: boolean;
  fix_entry?: string | null;
}

export interface FinaliseChecklist {
  status: BatchStatus;
  organisation: string;
  items: { code: string; ok: boolean; message: string }[];
  ready: boolean;
  finalise: { locks: string[]; lock_date: string; archived: string[] } | null;
}

export interface AuditReportRow {
  when: string;
  action: string;
  record_type: string;
  record: string;
  file: string;
  row: string;
  changes: string;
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
  build: (org: string, batch: string) =>
    apiRequest<Record<string, unknown>>(`${batchUrl(org, batch)}/decisions/build`, {
      method: "POST",
    }),
  decisions: (
    org: string,
    batch: string,
    query: {
      kind: DecisionKind;
      decision?: DecisionState;
      q?: string;
      offset?: number;
      limit?: number;
    },
  ) => {
    const params = new URLSearchParams();
    for (const [key, value] of Object.entries(query)) {
      if (value !== undefined && value !== "") params.set(key, String(value));
    }
    return apiRequest<DecisionPage>(`${batchUrl(org, batch)}/decisions?${params.toString()}`);
  },
  decide: (org: string, batch: string, change: DecisionChange) =>
    apiRequest<{ updated: number; results: Decision[]; left: Decision[] }>(
      `${batchUrl(org, batch)}/decisions`,
      { method: "PATCH", body: change },
    ),
  dryRun: (org: string, batch: string) =>
    apiRequest<DryRunReport>(`${batchUrl(org, batch)}/dry-run`, { method: "POST" }),
  dryRunReport: (org: string, batch: string) =>
    apiRequest<DryRunReport>(`${batchUrl(org, batch)}/dry-run`),
  startImport: (org: string, batch: string) =>
    apiRequest<{ job: string } | Refusal>(`${batchUrl(org, batch)}/import`, { method: "POST" }),
  importState: (org: string, batch: string) =>
    apiRequest<ImportState>(`${batchUrl(org, batch)}/import`),
  exceptions: (org: string, batch: string) =>
    apiRequest<{ checked_at: string; items: ImportException[] }>(
      `${batchUrl(org, batch)}/exceptions`,
    ),
  checkExceptions: (org: string, batch: string) =>
    apiRequest<{ checked_at: string; items: ImportException[] }>(
      `${batchUrl(org, batch)}/exceptions`,
      { method: "POST" },
    ),
  draftFix: (org: string, batch: string, key: string) =>
    apiRequest<{ journal: string; status: string } | Refusal>(
      `${batchUrl(org, batch)}/exceptions/fix`,
      { method: "POST", body: { key } },
    ),
  undo: (org: string, batch: string, reason: string) =>
    apiRequest<{ counts: Record<string, number> } | Refusal>(`${batchUrl(org, batch)}/undo`, {
      method: "POST",
      body: { reason },
    }),
  finaliseChecklist: (org: string, batch: string) =>
    apiRequest<FinaliseChecklist>(`${batchUrl(org, batch)}/finalise`),
  finalise: (org: string, batch: string, confirm: string) =>
    apiRequest<{ locks: string[]; lock_date: string } | Refusal>(
      `${batchUrl(org, batch)}/finalise`,
      { method: "POST", body: { confirm } },
    ),
  auditReport: (org: string, batch: string, filters: { action?: string; record_type?: string }) => {
    const params = new URLSearchParams({ limit: "2000" });
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    return apiRequest<{ count: number; results: AuditReportRow[] }>(
      `${batchUrl(org, batch)}/audit?${params.toString()}`,
    );
  },
  tieout: (org: string, batch: string) =>
    apiRequest<Tieout>(`${batchUrl(org, batch)}/tieout`, { method: "POST" }),
  tieoutReport: (org: string, batch: string) =>
    apiRequest<Tieout>(`${batchUrl(org, batch)}/tieout`),
  tieoutDrill: (org: string, batch: string, code: string, date: string) =>
    apiRequest<TieoutDrill>(
      `${batchUrl(org, batch)}/tieout/drill?${new URLSearchParams({ code, date }).toString()}`,
    ),
  dryRunRows: (org: string, batch: string, filters: { export_type?: string; action?: string }) => {
    const params = new URLSearchParams({ limit: "1000" });
    for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
    return apiRequest<{ count: number; results: ReportRow[] }>(
      `${batchUrl(org, batch)}/dry-run/rows?${params.toString()}`,
    );
  },
};

export function dryRunExportUrl(
  org: string,
  batch: string,
  fileType: "csv" | "xlsx" | "pdf",
  filters: { export_type?: string; action?: string },
): string {
  const params = new URLSearchParams({ file_type: fileType });
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  return `${batchUrl(org, batch)}/dry-run/export?${params.toString()}`;
}

export function auditExportUrl(
  org: string,
  batch: string,
  fileType: "csv" | "xlsx" | "pdf",
  filters: { action?: string; record_type?: string },
): string {
  const params = new URLSearchParams({ file_type: fileType });
  for (const [key, value] of Object.entries(filters)) if (value) params.set(key, value);
  return `${batchUrl(org, batch)}/audit/export?${params.toString()}`;
}
