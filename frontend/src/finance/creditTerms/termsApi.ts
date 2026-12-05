/**
 * Client for the payment terms master (FN-04-T13, B-01 terms): `GET` / `POST
 * /api/v1/o/<org>/payment-terms`, `GET` / `PATCH …/payment-terms/<id>`. Every call resolves
 * (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { TermsForSummary } from "./termsSummary";

export interface PaymentTerm extends Required<TermsForSummary> {
  id: string;
  code: string;
  name: string;
  name_i18n: Record<string, string>;
  discount_base: "total" | "pre_tax";
  discount_tax_adjust: boolean;
  late_interest_annual_pct: string;
  status: "active" | "archived";
  /** The summary sentence per language, from the server. */
  summary: Record<string, string>;
}

/** What the editor sends: every editable field (PATCH may send a subset). */
export type PaymentTermChanges = Partial<
  Omit<PaymentTerm, "id" | "code" | "name" | "late_interest_annual_pct" | "summary">
>;

export interface TermRefusal {
  code?: string;
  errors?: Record<string, string[]>;
  detail?: string;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payment-terms`;

export const termsApi = {
  list: (org: string, status = "all"): Promise<ApiResult<{ results: PaymentTerm[] }>> =>
    apiRequest<{ results: PaymentTerm[] }>(`${base(org)}?status=${encodeURIComponent(status)}`),
  create: (org: string, body: PaymentTermChanges): Promise<ApiResult<PaymentTerm>> =>
    apiRequest<PaymentTerm>(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: PaymentTermChanges): Promise<ApiResult<PaymentTerm>> =>
    apiRequest<PaymentTerm>(`${base(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
};
