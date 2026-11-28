/**
 * Supplier credits API client (E-03-T07): `/api/v1/o/<org>/supplier-credits…` — drafts on the
 * bill's grid, the journal preview, approve, the supplier's open bills (the apply panel), apply to
 * one or more bills in one request, and a refund received into a bank account.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { BillLine, BillLineInput, Refusal, TaxMode } from "../api";

export type SupplierCreditStatus = "draft" | "approved" | "partially_applied" | "applied" | "void";

export interface SupplierCreditRow {
  id: string;
  status: SupplierCreditStatus;
  supplier: { id: string; name: string };
  supplier_reference: string;
  reference: string;
  date: string;
  total: string;
  amount_applied: string;
  amount_refunded: string;
  remaining: string;
  url: string;
}

export interface OpenBill {
  id: string;
  number: string;
  supplier_invoice_no: string;
  date: string;
  due_date: string | null;
  total: string;
  amount_due: string;
  url: string;
}

export interface SupplierCredit extends SupplierCreditRow {
  bill: OpenBill | null;
  currency: string;
  tax_mode: TaxMode;
  discount_type: "none" | "amount" | "percent";
  discount_value: string;
  notes: string;
  subtotal: string;
  discount_total: string;
  tax_total: string;
  version: number;
  journal: string | null;
  approved_at: string | null;
  lines: Omit<BillLine, "po_line">[];
  applications: {
    id: string;
    date: string;
    amount: string;
    bill: { id: string; number: string };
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

export interface SupplierCreditInput {
  supplier: string;
  date: string;
  supplier_reference: string;
  reference: string;
  tax_mode: TaxMode;
  notes: string;
  lines: BillLineInput[];
  version?: number;
}

export interface CreditList {
  count: number;
  page: number;
  pages: number;
  counts: Record<SupplierCreditStatus, number>;
  results: SupplierCreditRow[];
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/supplier-credits`;
const one = (org: string, id: string) => `${base(org)}/${encodeURIComponent(id)}`;

type Result<T> = Promise<ApiResult<T>>;

export const supplierCreditsApi = {
  list: (org: string, query: Record<string, string> = {}): Result<CreditList> => {
    const search = new URLSearchParams(query).toString();
    return apiRequest(search ? `${base(org)}?${search}` : base(org));
  },
  get: (org: string, id: string): Result<SupplierCredit> => apiRequest(one(org, id)),
  create: (org: string, body: SupplierCreditInput): Result<SupplierCredit & Refusal> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: SupplierCreditInput): Result<SupplierCredit & Refusal> =>
    apiRequest(one(org, id), { method: "PATCH", body }),
  approve: (org: string, id: string): Result<SupplierCredit & Refusal> =>
    apiRequest(`${one(org, id)}/approve`, { method: "POST", body: {} }),
  bills: (org: string, id: string): Result<{ remaining: string; results: OpenBill[] }> =>
    apiRequest(`${one(org, id)}/bills`),
  apply: (
    org: string,
    id: string,
    body: { date?: string | null; applications: { bill: string; amount: string }[] },
  ): Result<SupplierCredit & Refusal> =>
    apiRequest(`${one(org, id)}/apply`, { method: "POST", body }),
  refund: (
    org: string,
    id: string,
    body: { bank_account: string; date: string; amount: string; reference: string },
  ): Result<SupplierCredit & Refusal> =>
    apiRequest(`${one(org, id)}/refund`, { method: "POST", body }),
};

export function supplierCreditUrl(org: string, id?: string): string {
  return id ? `/o/${org}/purchases/supplier-credits/${id}` : `/o/${org}/purchases/supplier-credits`;
}
