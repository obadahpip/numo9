/**
 * Credit notes API client (D-06-T08): `/api/v1/o/<org>/credit-notes…` — drafts on the invoice
 * grid, "Credit this invoice", the journal preview and period ribbon, approve (with the late
 * adjustment for a filed period), the customer's open invoices (the apply panel), apply to one or
 * more invoices in one request, a refund from a bank account, the PDF. A package without credit
 * notes answers 402 with the locked panel's details (gap-14): the screens show it in place.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type {
  DiscountType,
  InvoiceLine,
  InvoiceLineInput,
  JournalRow,
  PeriodRibbon,
  Refusal,
  TaxMode,
} from "../invoices/api";

export type CreditNoteStatus =
  "draft" | "awaiting_approval" | "approved" | "partially_applied" | "applied" | "void";

export const CREDIT_NOTE_STATUSES: readonly CreditNoteStatus[] = [
  "draft",
  "awaiting_approval",
  "approved",
  "partially_applied",
  "applied",
  "void",
];

export interface CreditNoteRow {
  id: string;
  number: string;
  status: CreditNoteStatus;
  status_label: string;
  customer: { id: string; name: string };
  invoice: { id: string; number: string; url: string } | null;
  reference: string;
  date: string;
  currency: string;
  total: string;
  amount_applied: string;
  amount_refunded: string;
  remaining: string;
  url: string;
}

export interface CreditNote extends CreditNoteRow {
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
  approved_at: string | null;
  approved_by: string;
  pdf: string;
  lines: InvoiceLine[];
  applications: {
    id: string;
    date: string;
    amount: string;
    invoice: { id: string; number: string };
    removed: boolean;
    url: string;
  }[];
  refunds: {
    id: string;
    date: string;
    amount: string;
    reference: string;
    bank_account: { id: string; name: string };
    journal: string | null;
  }[];
}

export interface CreditNoteInput {
  customer: string;
  date: string;
  invoice?: string | null;
  reference: string;
  tax_mode: TaxMode;
  notes: string;
  lines: InvoiceLineInput[];
  version?: number;
}

export interface OpenInvoice {
  id: string;
  number: string;
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_due: string;
  url: string;
}

export interface CreditNoteList {
  count: number;
  page: number;
  pages: number;
  counts: Record<CreditNoteStatus, number>;
  results: CreditNoteRow[];
}

export interface CreditNotePreview {
  journal: { posted: boolean; complete: boolean; lines: JournalRow[]; problem?: string };
  period: PeriodRibbon;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/credit-notes`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T>>;

export const creditNotesApi = {
  list: (org: string, query: Record<string, string> = {}): Result<CreditNoteList & Refusal> => {
    const search = new URLSearchParams(query).toString();
    return apiRequest(search ? `${base(org)}?${search}` : base(org));
  },
  get: (org: string, id: string): Result<CreditNote & Refusal> => apiRequest(one(org, id)),
  create: (org: string, body: CreditNoteInput): Result<CreditNote & Refusal> =>
    apiRequest(base(org), { method: "POST", body }),
  fromInvoice: (org: string, invoice: string): Result<CreditNote & Refusal> =>
    apiRequest(`${base(org)}/from-invoice`, { method: "POST", body: { invoice } }),
  update: (org: string, id: string, body: CreditNoteInput): Result<CreditNote & Refusal> =>
    apiRequest(one(org, id), { method: "PATCH", body }),
  remove: (org: string, id: string): Result<Refusal> =>
    apiRequest(one(org, id), { method: "DELETE" }),
  preview: (org: string, id: string): Result<CreditNotePreview> =>
    apiRequest(`${one(org, id)}/preview`),
  approve: (org: string, id: string, lateAdjustment = false): Result<CreditNote & Refusal> =>
    apiRequest(`${one(org, id)}/approve`, {
      method: "POST",
      body: lateAdjustment ? { late_adjustment: true } : {},
    }),
  invoices: (
    org: string,
    id: string,
  ): Result<{ remaining: string; usable: boolean; results: OpenInvoice[] }> =>
    apiRequest(`${one(org, id)}/invoices`),
  apply: (
    org: string,
    id: string,
    body: { date?: string | null; applications: { invoice: string; amount: string }[] },
  ): Result<CreditNote & Refusal> => apiRequest(`${one(org, id)}/apply`, { method: "POST", body }),
  refund: (
    org: string,
    id: string,
    body: { bank_account: string; date: string; amount: string; reference: string },
  ): Result<CreditNote & Refusal> => apiRequest(`${one(org, id)}/refund`, { method: "POST", body }),
};

export function creditNoteUrl(org: string, id?: string): string {
  return id ? `/o/${org}/sales/credit-notes/${id}` : `/o/${org}/sales/credit-notes`;
}

/** The feature keys of credit notes (Accounting, never a separate product — gap-06). */
export const CREDIT_NOTES_READ = "accounting.credit_notes.read";
export const CREDIT_NOTES_WRITE = "accounting.credit_notes.write";
