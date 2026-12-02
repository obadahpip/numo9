/**
 * Client for the capture API (E-05-T14), under `/api/v1/o/<org>/capture/items…`. Every call
 * resolves (never throws on an HTTP error): screens branch on `status` and `code`.
 */
import { apiRequest, type ApiResult, type Numo9Error } from "@/auth/client";

export type Band = "high" | "medium" | "low";
export type CaptureTab = "review" | "failed" | "reading" | "confirmed" | "dismissed";
export type CreateKind = "bill" | "expense" | "asset";
export type JobStatus = "queued" | "running" | "done" | "failed";

export const TABS: readonly CaptureTab[] = [
  "review",
  "failed",
  "reading",
  "confirmed",
  "dismissed",
];

/** A region of a page, normalised 0–1 from the top-left corner. */
export interface Region {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
}

export interface CaptureField {
  name: string;
  value: string;
  raw_text: string;
  /** "0.000"–"1.000". */
  confidence: string;
  band: Band;
  bbox: Region | null;
  source: string;
  corrected: boolean;
}

export interface CreatedLink {
  kind: CreateKind;
  id: string;
  url: string;
}

export interface CaptureItemRow {
  id: string;
  document: {
    id: string;
    name: string;
    mime: string;
    size: number;
    source: "upload" | "email";
    preview_status: string;
    period: string;
    tax_year: number | null;
  };
  status: JobStatus;
  status_label: string;
  review_status: "pending" | "confirmed" | "dismissed";
  provider: string;
  error_code: string;
  error_message: string;
  supplier: { id: string; name: string } | null;
  summary: {
    supplier_name: string;
    date: string;
    total: string;
    currency: string;
    invoice_number: string;
  };
  min_confidence: string | null;
  band: Band;
  counts: Record<Band, number>;
  all_high: boolean;
  created: CreatedLink | null;
  created_at: string;
}

export interface BillLink {
  id: string;
  number: string;
  supplier_invoice_no: string;
  date: string;
  total: string;
  status: string;
  url: string;
}

export interface CaptureItem extends CaptureItemRow {
  fields: CaptureField[];
  pages: { number: number; width: number; height: number }[];
  checks: {
    totals?: "ok" | "mismatch" | "incomplete";
    subtotal?: string;
    tax_total?: string;
    total?: string;
    sum?: string;
  };
  supplier_match: {
    match?: "bn" | "name" | "";
    contact?: string | null;
    contact_name?: string;
    candidates?: { id: string; name: string; score: number }[];
    suggestion?: { display_name?: string; bn?: string; province?: string };
  };
  tax: { code?: string; name?: string; check?: string; source?: string };
  language: string;
  notes: { code: string; message: string }[];
  lines: { description: string; amount: string }[];
  duplicates: { existing: BillLink | null; suspects: { id: string; message: string }[] };
  document_date: string | null;
  duration_ms: number | null;
  attempts: number;
  queue: { position: number | null; total: number; previous: string | null; next: string | null };
}

export interface CaptureList {
  tab: CaptureTab;
  counts: Record<CaptureTab, number>;
  results: CaptureItemRow[];
}

export interface ConfirmBody {
  kind: CreateKind;
  supplier?: string | null;
  create_supplier?: { display_name: string; bn?: string } | null;
  supplier_name?: string;
  invoice_number?: string;
  date: string;
  due_date?: string | null;
  currency?: string;
  subtotal?: string | null;
  gst?: string | null;
  hst?: string | null;
  qst?: string | null;
  pst?: string | null;
  tax_total?: string | null;
  total: string;
  account?: string | null;
  tax_code?: string | null;
  description?: string;
  acknowledge_similar?: boolean;
}

export interface ConfirmRefusal extends Numo9Error {
  existing?: BillLink | null;
  suspects?: { id: string; message: string }[];
}

export interface BulkResult {
  confirmed: { id: string; created: CreatedLink | null }[];
  skipped: { id: string; code: string }[];
}

type Result<T> = Promise<ApiResult<T & Numo9Error>>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/capture/items`;

/** The page image the viewer draws the regions on (same origin: the session cookie applies). */
export function pageUrl(org: string, id: string, page: number): string {
  return `${base(org)}/${encodeURIComponent(id)}/pages/${page}`;
}

export const captureApi = {
  list: (org: string, tab: CaptureTab = "review"): Result<CaptureList> =>
    apiRequest(`${base(org)}?tab=${tab}`),
  get: (org: string, id: string): Result<CaptureItem> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`),
  confirm: (
    org: string,
    id: string,
    body: ConfirmBody,
  ): Promise<ApiResult<{ item: CaptureItem; created: CreatedLink } & ConfirmRefusal>> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/confirm`, { method: "POST", body }),
  dismiss: (org: string, id: string): Result<CaptureItem> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/dismiss`, { method: "POST" }),
  retry: (org: string, id: string): Result<CaptureItem> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/retry`, { method: "POST" }),
  bulkConfirm: (org: string, ids: string[]): Result<BulkResult> =>
    apiRequest(`${base(org)}/bulk-confirm`, { method: "POST", body: { ids } }),
};
