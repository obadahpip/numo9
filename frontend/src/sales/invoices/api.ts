/**
 * Invoices API client (D-03a-T11): `/api/v1/o/<org>/invoices…` — drafts, the editor's preview
 * (journal, period ribbon, approval rule, credit check, duplicate suspects), approve / void /
 * copy.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { CreditNoteRow } from "../credit-notes/api";

/** The invoices list tabs (D-09-T08): the overview tiles are four of them, counted the same way. */
export const INVOICE_TABS = [
  "all",
  "draft",
  "awaiting_approval",
  "awaiting_payment",
  "overdue",
  "paid",
  "credit_notes",
  "void",
] as const;
export type InvoiceTab = (typeof INVOICE_TABS)[number];

export function isInvoiceTab(value: unknown): value is InvoiceTab {
  return typeof value === "string" && (INVOICE_TABS as readonly string[]).includes(value);
}

export type InvoiceStatus =
  "draft" | "awaiting_approval" | "approved" | "sent" | "partially_paid" | "paid" | "void";
export type TaxMode = "exclusive" | "inclusive" | "no_tax";
export type DiscountType = "none" | "amount" | "percent";

export interface InvoiceLine {
  id: string;
  position: number;
  item: { id: string; name: string } | null;
  description: string;
  quantity: string;
  unit_price: string;
  discount_type: DiscountType;
  discount_value: string;
  account: { id: string; code: string; name: string } | null;
  tax_code: { id: string; code: string } | null;
  tax_overridden: boolean;
  tracking: Record<string, string>;
  /** The line's project (J-01-T08); absent from older payloads. */
  project?: { id: string; code: string; name: string } | null;
  net: string;
  tax_amount: string;
  amount: string;
  /** Units of measure (H-02-T08): the unit entered, the base quantity and unit. */
  unit?: { id: string; code: string; name: string } | null;
  base_qty?: string | null;
  base_unit?: { id: string; code: string; name: string } | null;
  base_unit_price?: string | null;
  unit_warning?: string | null;
  /** J-03: set on a line carrying billed time or expenses (its entries follow the key). */
  billable_key?: string | null;
}

export interface Invoice {
  /** Early-payment discount still offered (E-07-T08); null without one. */
  discount_available?: string | null;
  discount_until?: string | null;
  discount_days_left?: number | null;
  discount_pay?: string | null;
  id: string;
  number: string;
  status: InvoiceStatus;
  status_label: string;
  customer: { id: string; name: string };
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_paid: string;
  amount_due: string;
  url: string;
  terms: string | null;
  currency: string;
  tax_mode: TaxMode;
  ship_to_country: string;
  ship_to_province: string;
  discount_type: DiscountType;
  discount_value: string;
  notes: string;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  version: number;
  journal: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  approved_by: string;
  sent_at: string | null;
  voided_at: string | null;
  pdf: string;
  attachments: { id: string; name: string }[];
  lines: InvoiceLine[];
  /** Tax per component as posted (`[{key, name, amount}]`). */
  taxes?: { key: string; name: string; amount: string }[];
  credit_warning?: string;
  /** The current revision (D-03b): 0 as first approved, null before approval. */
  revision?: number | null;
  /** The number it is shown with: "101", "101-1". */
  number_display?: string;
}

export interface InvoiceLineInput {
  description: string;
  quantity: string;
  unit_price: string;
  discount_type: DiscountType;
  discount_value: string;
  account: string | null;
  tax_code: string | null;
  tax_overridden?: boolean;
  /** The unit entered (H-02-T13); left out: the item's sales unit. */
  unit?: string | null;
  /** J-03: the key of a line carrying billed time or expenses — sent back so they stay billed. */
  billable_key?: string;
}

export interface InvoiceInput {
  customer: string;
  date: string;
  due_date?: string | null;
  reference: string;
  tax_mode: TaxMode;
  discount_type?: DiscountType;
  discount_value?: string;
  notes: string;
  lines: InvoiceLineInput[];
  attachments?: string[];
  version?: number;
}

export interface JournalRow {
  account: string;
  name: string;
  debit: string;
  credit: string;
  description: string;
}

export interface PeriodRibbon {
  date: string;
  ar_lock: string | null;
  locked: boolean;
  lock: { module: string; level: string; date: string } | null;
  tax_period: {
    start: string;
    end: string;
    status: string;
    filed: boolean;
    due_date: string;
  } | null;
}

export interface InvoicePreview {
  journal: {
    posted: boolean;
    complete: boolean;
    lines: JournalRow[];
    problem?: string;
  };
  period: PeriodRibbon;
  /** Why approval is needed (`threshold` / `limit`), or null. */
  approval: string | null;
  credit: { outcome: string; message: string };
  duplicates: unknown[];
}

export interface Refusal {
  code?: string;
  detail?: string;
  params?: Record<string, unknown>;
  [field: string]: unknown;
}

export interface InvoiceList {
  count: number;
  page: number;
  pages: number;
  counts: Record<InvoiceStatus, number>;
  results: Invoice[];
}

/** A row of the invoices list (D-09-T05): the invoice at its current revision. */
export interface InvoiceListRow {
  kind: "invoice";
  id: string;
  number: string;
  number_display: string;
  revision: number | null;
  revised: boolean;
  overdue: boolean;
  status: InvoiceStatus;
  status_label: string;
  is_opening: boolean;
  customer: { id: string; name: string };
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_paid: string;
  amount_due: string;
  url: string;
}

export interface InvoiceTabCount {
  key: InvoiceTab;
  label: string;
  /** `null` when the package has no credit notes (the tab is shown locked). */
  count: number | null;
  amount: string | null;
  gated: boolean;
}

/** `GET invoices?tab=…` (D-09-T05): the tab's rows and every tab's count. */
export interface InvoiceListPage {
  count: number;
  page: number;
  pages: number;
  page_size: number;
  tab: InvoiceTab;
  sort: string[];
  show_voided: boolean;
  as_of: string;
  counts: Record<InvoiceStatus, number>;
  tabs: InvoiceTabCount[];
  results: InvoiceListRow[] | (CreditNoteRow & { kind: "credit_note" })[];
}

export interface InvoiceListQuery {
  tab?: InvoiceTab;
  q?: string;
  sort?: string;
  page?: number;
  showVoided?: boolean;
}

export type BulkAction = "approve" | "send" | "statements" | "export" | "print";
export type BulkOutcome = "pending" | "succeeded" | "skipped" | "failed" | "cancelled";

/** A bulk action of the list (D-09-T04): one row per invoice (per customer for statements). */
export interface BulkJob {
  id: string;
  action: BulkAction;
  action_label: string;
  status: "queued" | "running" | "completed";
  total: number;
  counts: Record<BulkOutcome, number>;
  created_at: string;
  finished_at: string | null;
  file: string | null;
  results: string;
  rows: {
    position: number;
    label: string;
    invoice: { id: string; url: string } | null;
    customer: { id: string; name: string } | null;
    outcome: BulkOutcome;
    reason: string;
    message: string;
  }[];
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/invoices`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T>>;

export const invoicesApi = {
  list: (org: string, query: Record<string, string> = {}): Result<InvoiceList> => {
    const search = new URLSearchParams(query).toString();
    return apiRequest(search ? `${base(org)}?${search}` : base(org));
  },
  /** The list tab with every tab's count (D-09-T05). */
  listTab: (
    org: string,
    query: InvoiceListQuery & Record<string, unknown> = {},
  ): Result<InvoiceListPage & Refusal> => {
    const search = new URLSearchParams();
    search.set("tab", query.tab ?? "all");
    if (query.q?.trim()) search.set("q", query.q.trim());
    if (query.sort) search.set("sort", query.sort);
    if (query.page && query.page > 1) search.set("page", String(query.page));
    if (query.showVoided) search.set("show_voided", "1");
    return apiRequest(`${base(org)}?${search.toString()}`);
  },
  bulk: (org: string, action: BulkAction, invoices: string[]): Result<BulkJob & Refusal> =>
    apiRequest(`${base(org)}/bulk`, { method: "POST", body: { action, invoices } }),
  bulkJob: (org: string, id: string): Result<BulkJob> =>
    apiRequest(`${base(org)}/bulk/${encodeURIComponent(id)}`),
  get: (org: string, id: string): Result<Invoice> => apiRequest(one(org, id)),
  create: (org: string, body: InvoiceInput): Result<Invoice & Refusal> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: InvoiceInput): Result<Invoice & Refusal> =>
    apiRequest(one(org, id), { method: "PATCH", body }),
  remove: (org: string, id: string): Result<Refusal> =>
    apiRequest(one(org, id), { method: "DELETE" }),
  preview: (org: string, id: string): Result<InvoicePreview> =>
    apiRequest(`${one(org, id)}/preview`),
  approve: (org: string, id: string, lateAdjustment = false): Result<Invoice & Refusal> =>
    apiRequest(`${one(org, id)}/approve`, {
      method: "POST",
      body: lateAdjustment ? { late_adjustment: true } : {},
    }),
  void: (
    org: string,
    id: string,
    body: { date?: string; reason?: string },
  ): Result<Invoice & Refusal> => apiRequest(`${one(org, id)}/void`, { method: "POST", body }),
  copy: (
    org: string,
    id: string,
    to: "invoice" | "quote",
  ): Result<(Invoice | { id: string; number: string; url: string }) & Refusal> =>
    apiRequest(`${one(org, id)}/copy`, { method: "POST", body: { to } }),
};

export function invoiceUrl(org: string, id: string): string {
  return `/o/${org}/sales/invoices/${id}`;
}
