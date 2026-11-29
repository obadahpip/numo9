/**
 * Batch payments and cheques API client (E-06-T11): `/api/v1/o/<org>/payment-batches…` — the
 * builder's candidate bills, draft batches, the EFT file (generate, download, mark as sent,
 * confirm), cheque batches (issue cheques) — and `/cheques…`, the cheque register (void,
 * reprint, print, mark cleared, positive pay).
 */
import { apiRequest, formCsrfToken, type ApiResult } from "@/auth/client";

import type { Refusal } from "../api";

export type PaymentMethod = "eft" | "cheque" | "bank";
export type BatchStatus = "draft" | "generated" | "sent" | "confirmed" | "cancelled";
export type ChequeStatus = "issued" | "printed" | "cleared" | "void" | "stale";

export interface DiscountOffer {
  amount: string;
  pct: string;
  until: string;
  days_left: number;
}

export interface CandidateBill {
  id: string;
  number: string;
  supplier_invoice_no: string;
  supplier: { id: string; name: string };
  date: string;
  due_date: string | null;
  total: string;
  amount_due: string;
  /** Why the supplier can't be paid by EFT (no bank details), or null. */
  excluded: string | null;
  discount: DiscountOffer | null;
  url: string;
}

export interface BatchRow {
  id: string;
  method: PaymentMethod;
  status: BatchStatus;
  payment_date: string;
  reference: string;
  total: string;
  bank_account: { id: string; name: string };
  file_name: string;
  file_sha256: string;
  file_creation_number: number | null;
  url: string;
}

export interface ChequeRow {
  id: string;
  number: string;
  status: ChequeStatus;
  stale: boolean;
  date: string;
  amount: string;
  currency: string;
  payee: { id: string; name: string };
  memo: string;
  bank_account: { id: string; name: string };
  batch: string | null;
  printed_at: string | null;
  cleared_on: string | null;
  voided_at: string | null;
  void_reason: string;
  reissue_of: string | null;
}

export interface BatchPayment {
  id: string;
  status: "pending" | "posted" | "void";
  amount: string;
  discount: string;
  reference: string;
  supplier: { id: string; name: string };
  bill: {
    id: string;
    number: string;
    supplier_invoice_no: string;
    due_date: string | null;
    url: string;
  };
  cheque: string | null;
  void_reason: string;
}

export interface Batch extends BatchRow {
  clearing_account: { id: string; name: string } | null;
  generated_at: string | null;
  sent_at: string | null;
  confirmed_at: string | null;
  cancelled_at: string | null;
  cancel_reason: string;
  discount_total: string;
  payments: BatchPayment[];
  cheques: ChequeRow[];
}

export interface BatchInput {
  bank_account: string;
  method: PaymentMethod;
  payment_date: string;
  reference: string;
  /** `discount` left out: worked out from the payment term when the payment posts (E-07-T04);
   * `discount_override` apply / skip it with a reason (E-07-T06). */
  payments: {
    bill: string;
    amount: string;
    discount?: string;
    discount_override?: "apply" | "skip";
    discount_reason?: string;
  }[];
}

export interface Page<Row, Status extends string> {
  count: number;
  page: number;
  pages: number;
  counts: Record<Status, number>;
  results: Row[];
}

export interface ChequePage extends Page<ChequeRow, ChequeStatus> {
  presets: { key: string; label: string }[];
}

const root = (org: string) => `/api/v1/o/${encodeURIComponent(org)}`;
const batches = (org: string) => `${root(org)}/payment-batches`;
const batch = (org: string, id: string) => `${batches(org)}/${encodeURIComponent(id)}`;
const cheques = (org: string) => `${root(org)}/cheques`;
const cheque = (org: string, id: string) => `${cheques(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T>>;
const search = (query: Record<string, string>) => {
  const text = new URLSearchParams(query).toString();
  return text ? `?${text}` : "";
};
const act = <T>(url: string, body: unknown = {}): Result<T & Refusal> =>
  apiRequest(url, { method: "POST", body });

export const paymentsApi = {
  list: (org: string, query: Record<string, string> = {}): Result<Page<BatchRow, BatchStatus>> =>
    apiRequest(`${batches(org)}${search(query)}`),
  candidates: (
    org: string,
    bankAccount: string,
    method: PaymentMethod,
  ): Result<{ method: PaymentMethod; today: string; results: CandidateBill[] }> =>
    apiRequest(`${batches(org)}/candidates${search({ bank_account: bankAccount, method })}`),
  get: (org: string, id: string): Result<Batch> => apiRequest(batch(org, id)),
  create: (org: string, body: BatchInput): Result<Batch & Refusal> =>
    apiRequest(batches(org), { method: "POST", body }),
  generate: (org: string, id: string) => act<Batch>(`${batch(org, id)}/generate`),
  markSent: (org: string, id: string) => act<Batch>(`${batch(org, id)}/mark-sent`),
  confirm: (org: string, id: string) => act<Batch>(`${batch(org, id)}/confirm`),
  issueCheques: (org: string, id: string) => act<Batch>(`${batch(org, id)}/issue-cheques`),
  post: (org: string, id: string) => act<Batch>(`${batch(org, id)}/post`),
  cancel: (org: string, id: string, reason: string) =>
    act<Batch>(`${batch(org, id)}/cancel`, { reason }),
  fileUrl: (org: string, id: string) => `${batch(org, id)}/file`,
  cheques: (org: string, query: Record<string, string> = {}): Result<ChequePage> =>
    apiRequest(`${cheques(org)}${search(query)}`),
  chequePdfUrl: (org: string, id: string) => `${cheque(org, id)}/pdf`,
  voidCheque: (org: string, id: string, reason: string) =>
    act<ChequeRow>(`${cheque(org, id)}/void`, { reason }),
  reprint: (org: string, id: string, reason: string) =>
    act<ChequeRow>(`${cheque(org, id)}/reprint`, { reason }),
  markCleared: (org: string, ids: string[], clearedOn?: string) =>
    act<{ results: ChequeRow[] }>(`${cheques(org)}/mark-cleared`, {
      cheques: ids,
      ...(clearedOn ? { cleared_on: clearedOn } : {}),
    }),
  markStale: (org: string, id: string) => act<ChequeRow>(`${cheque(org, id)}/stale`),
  /** The print run's PDF (issued cheques become Printed), or the refusal's text. */
  print: async (org: string, ids: string[]): Promise<Blob | string> => {
    try {
      const response = await fetch(`${cheques(org)}/print`, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          Accept: "application/pdf, application/json",
          "Content-Type": "application/json",
          "X-CSRFToken": await formCsrfToken(),
        },
        body: JSON.stringify({ cheques: ids }),
      });
      if (response.ok) return await response.blob();
      const body = (await response.json().catch(() => ({}))) as Refusal;
      return body.detail ?? "";
    } catch {
      return "";
    }
  },
  positivePayUrl: (org: string, query: Record<string, string>) =>
    `${cheques(org)}/positive-pay${search(query)}`,
};

export function batchUrl(org: string, id?: string): string {
  return id ? `/o/${org}/purchases/payment-batches/${id}` : `/o/${org}/purchases/payment-batches`;
}

export function chequesUrl(org: string): string {
  return `/o/${org}/purchases/cheques`;
}
