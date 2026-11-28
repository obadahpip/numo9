/**
 * Recurring bills API client (E-03-T07): `/api/v1/o/<org>/recurring-bills…` — the templates
 * (list with next / last run and status, CRUD with the version check), pause / resume, the preview
 * of the next bill (placeholders and the supplier invoice number resolved, built by the generator
 * itself), the history of generated bills and skipped dates, and the schedule panel's dates. The
 * same shapes as recurring invoices (D-04-T07), supplier side.
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { HistoryPage, HistoryRun } from "@/documents/recurring/RunHistory";

import type { BillLine, BillLineInput, Refusal, TaxMode } from "../api";

export type RecurringBillMode = "draft" | "approve";
export type RecurringBillStatus = "active" | "paused" | "ended";

export interface RecurringBillRow {
  id: string;
  name: string;
  status: RecurringBillStatus;
  supplier: { id: string; name: string };
  supplier_invoice_no: string;
  reference: string;
  mode: RecurringBillMode;
  rrule: string;
  start_date: string;
  end_date: string | null;
  next_run: string | null;
  last_run: string | null;
  paused: boolean;
  generated: number;
  skipped: number;
  url: string;
}

/** A template line: the bill line without figures or PO line (the preview calculates them). */
export type RecurringBillLine = Omit<BillLine, "net" | "tax_amount" | "amount" | "po_line">;

export interface RecurringBillTemplate extends RecurringBillRow {
  terms: string | null;
  currency: string;
  tax_mode: TaxMode;
  discount_type: "none" | "amount" | "percent";
  discount_value: string;
  department: string;
  notes: string;
  version: number;
  created_by: string;
  unknown_placeholders: string[];
  lines: RecurringBillLine[];
}

export interface RecurringBillInput {
  name: string;
  supplier: string;
  supplier_invoice_no: string;
  reference: string;
  tax_mode: TaxMode;
  department: string;
  notes: string;
  rrule: string;
  start_date: string;
  end_date: string | null;
  mode: RecurringBillMode;
  paused?: boolean;
  lines: BillLineInput[];
  version?: number;
}

export interface PreviewBill {
  date: string;
  due_date: string | null;
  supplier: { id: string; name: string };
  supplier_invoice_no: string;
  reference: string;
  notes: string;
  tax_mode: TaxMode;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  total: string;
  lines: Omit<BillLine, "id" | "po_line">[];
  period: { start: string; end: string };
  skip: { code: string; message: string } | null;
}

export interface RecurringBillPreview {
  bill: PreviewBill | null;
  dates: string[];
  status: RecurringBillStatus;
}

export interface RecurringBillRun extends HistoryRun {
  bill: {
    id: string;
    number: string;
    supplier_invoice_no: string;
    status: string;
    total: string;
    url: string;
  } | null;
}

export interface TemplatePage {
  count: number;
  page: number;
  pages: number;
  counts: Record<RecurringBillStatus, number>;
  results: RecurringBillRow[];
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/recurring-bills`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T>>;

export const recurringBillsApi = {
  list: (org: string, query: Record<string, string> = {}): Result<TemplatePage> => {
    const search = new URLSearchParams(query).toString();
    return apiRequest(search ? `${base(org)}?${search}` : base(org));
  },
  get: (org: string, id: string): Result<RecurringBillTemplate> => apiRequest(one(org, id)),
  create: (org: string, body: RecurringBillInput): Result<RecurringBillTemplate & Refusal> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (
    org: string,
    id: string,
    body: RecurringBillInput,
  ): Result<RecurringBillTemplate & Refusal> => apiRequest(one(org, id), { method: "PATCH", body }),
  remove: (org: string, id: string): Result<Refusal> =>
    apiRequest(one(org, id), { method: "DELETE" }),
  pause: (org: string, id: string): Result<RecurringBillTemplate & Refusal> =>
    apiRequest(`${one(org, id)}/pause`, { method: "POST", body: {} }),
  resume: (org: string, id: string): Result<RecurringBillTemplate & Refusal> =>
    apiRequest(`${one(org, id)}/resume`, { method: "POST", body: {} }),
  preview: (org: string, id: string, date?: string): Result<RecurringBillPreview & Refusal> =>
    apiRequest(
      date ? `${one(org, id)}/preview?${new URLSearchParams({ date })}` : `${one(org, id)}/preview`,
    ),
  history: (org: string, id: string, page = 1): Result<HistoryPage<RecurringBillRun>> =>
    apiRequest(`${one(org, id)}/history?page=${page}`),
  schedule: (
    org: string,
    body: { rrule: string; start_date: string; end_date: string | null; count: number },
  ): Result<{ dates: string[] } & Refusal> =>
    apiRequest(`${base(org)}/schedule`, { method: "POST", body }),
};

export function recurringBillUrl(org: string, id?: string): string {
  return id ? `/o/${org}/purchases/recurring-bills/${id}` : `/o/${org}/purchases/recurring-bills`;
}
