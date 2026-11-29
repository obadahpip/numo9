/**
 * Payments received and customer credits API client (D-05-T08): `/api/v1/o/<org>/payments-received…`
 * — record a payment (auto-allocated or with a plan; what no invoice takes is kept as a customer
 * credit), the allocation table's open invoices, allocate / unallocate / reallocate, delete (void);
 * and `/credits…` — list, apply to invoices, refund.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type PaymentStatus = "posted" | "void";

export interface Refusal {
  code?: string;
  detail?: string;
  params?: Record<string, unknown>;
  [field: string]: unknown;
}

export interface InvoiceRef {
  id: string;
  number: string;
  url: string;
}

export interface PaymentRow {
  id: string;
  status: PaymentStatus;
  status_label: string;
  customer: { id: string; name: string };
  bank_account: { id: string; name: string };
  date: string;
  amount: string;
  allocated: string;
  /** What the payment left as a customer credit. */
  credit: string;
  /** What the payment can still allocate (after an allocation was removed). */
  unallocated: string;
  currency: string;
  reference: string;
  url: string;
}

export interface Allocation {
  id: string;
  date: string;
  amount: string;
  invoice: InvoiceRef;
  removed_at: string | null;
}

export type CreditSource = "overpayment" | "prepayment" | "revision";

export interface CreditRow {
  id: string;
  source: CreditSource;
  source_label: string;
  customer: { id: string; name: string };
  date: string;
  amount: string;
  applied: string;
  refunded: string;
  remaining: string;
  currency: string;
  payment: { id: string; reference: string; url: string } | null;
  url: string;
}

export interface CreditDetail extends CreditRow {
  applications: Allocation[];
  refunds: {
    id: string;
    date: string;
    amount: string;
    reference: string;
    bank_account: { id: string; name: string };
    journal: string | null;
  }[];
}

export interface Payment extends PaymentRow {
  journal: string | null;
  version: number;
  allocations: Allocation[];
  credits: CreditRow[];
  reconciled: { id: string; bank_account: string } | null;
  /** Set on the answer to a new payment: the credit it created. */
  credit_created?: string;
}

export interface OpenInvoice {
  id: string;
  number: string;
  status: string;
  reference: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_due: string;
  suggested: string;
  url: string;
  /** Early-payment discount still offered (E-07-T08/T10); null without one. */
  discount_available?: string | null;
  discount_until?: string | null;
  discount_days_left?: number | null;
  discount_pay?: string | null;
}

export interface OpenInvoices {
  customer: { id: string; name: string };
  credit_available: string;
  results: OpenInvoice[];
}

export interface PaymentInput {
  customer: string;
  bank_account: string;
  date: string;
  amount: string;
  reference: string;
  /** `null`/absent: auto-allocate oldest due first; `[]`: keep it all as a credit. */
  allocations?: { invoice: string; amount: string }[] | null;
}

export interface Page<T> {
  count: number;
  page: number;
  pages: number;
  results: T[];
}

export type PaymentList = Page<PaymentRow> & { counts: Record<PaymentStatus, number> };
export type CreditList = Page<CreditRow> & { total_remaining: string };

const root = (org: string) => `/api/v1/o/${encodeURIComponent(org)}`;
const payments = (org: string) => `${root(org)}/payments-received`;
const payment = (org: string, id: string) => `${payments(org)}/${encodeURIComponent(id)}`;
const credits = (org: string) => `${root(org)}/credits`;
const credit = (org: string, id: string) => `${credits(org)}/${encodeURIComponent(id)}`;
const withQuery = (url: string, query: Record<string, string>) => {
  const search = new URLSearchParams(query).toString();
  return search ? `${url}?${search}` : url;
};

type Result<T> = Promise<ApiResult<T>>;
type Plan = { invoice: string; amount: string }[];

export const paymentsApi = {
  list: (org: string, query: Record<string, string> = {}): Result<PaymentList> =>
    apiRequest(withQuery(payments(org), query)),
  get: (org: string, id: string): Result<Payment> => apiRequest(payment(org, id)),
  openInvoices: (org: string, customer: string, amount = ""): Result<OpenInvoices> =>
    apiRequest(
      withQuery(`${payments(org)}/open-invoices`, amount ? { customer, amount } : { customer }),
    ),
  create: (org: string, body: PaymentInput): Result<Payment & Refusal> =>
    apiRequest(payments(org), { method: "POST", body }),
  remove: (org: string, id: string, reason: string): Result<Payment & Refusal> =>
    apiRequest(withQuery(payment(org, id), { reason }), { method: "DELETE" }),
  allocate: (org: string, id: string, allocations: Plan): Result<Payment & Refusal> =>
    apiRequest(`${payment(org, id)}/allocate`, { method: "POST", body: { allocations } }),
  unallocate: (
    org: string,
    id: string,
    allocation: string,
    reason: string,
  ): Result<Payment & Refusal> =>
    apiRequest(`${payment(org, id)}/unallocate`, {
      method: "POST",
      body: { allocation, reason },
    }),
};

export const creditsApi = {
  list: (org: string, query: Record<string, string> = {}): Result<CreditList> =>
    apiRequest(withQuery(credits(org), query)),
  get: (org: string, id: string): Result<CreditDetail> => apiRequest(credit(org, id)),
  invoices: (org: string, id: string): Result<{ remaining: string; results: OpenInvoice[] }> =>
    apiRequest(`${credit(org, id)}/invoices`),
  apply: (
    org: string,
    id: string,
    body: { date?: string | null; applications: Plan },
  ): Result<CreditDetail & Refusal> =>
    apiRequest(`${credit(org, id)}/apply`, { method: "POST", body }),
  refund: (
    org: string,
    id: string,
    body: { bank_account: string; date: string; amount: string; reference: string },
  ): Result<CreditDetail & Refusal> =>
    apiRequest(`${credit(org, id)}/refund`, { method: "POST", body }),
};

export function paymentsUrl(org: string, id?: string): string {
  return id ? `/o/${org}/sales/payments/${id}` : `/o/${org}/sales/payments`;
}

/** The Receive payment screen; with `invoice`, prefilled from that invoice (D-05-T10). */
export function receivePaymentUrl(org: string, invoice?: string): string {
  const url = `/o/${org}/sales/payments/new`;
  return invoice ? `${url}?invoice=${encodeURIComponent(invoice)}` : url;
}

export function customerCreditsUrl(org: string, customer?: string): string {
  const url = `/o/${org}/sales/customer-credits`;
  return customer ? `${url}?customer=${encodeURIComponent(customer)}` : url;
}
