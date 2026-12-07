/**
 * Client of the portal's services shop (P-03-T08): `/api/v1/o/<org>/portal/services…`. Every call
 * resolves (never throws on an HTTP error): screens branch on `status`; refusals carry
 * `{detail, code}` (and `quote` when the price changed).
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { BillingType } from "@/practice-services/api";

export interface TaxLine {
  key: string;
  kind: string;
  name: string;
  rate: string;
  amount: string;
}

export interface Quote {
  unit_price: string;
  quantity: string;
  subtotal: string;
  tax_code: string;
  tax_lines: TaxLine[];
  tax_total: string;
  total: string;
  currency: string;
  province: string;
}

export interface ShopService {
  id: string;
  name: string;
  code: string;
  description: string;
  billing_type: BillingType;
  unit_label: string;
  quote: Quote;
}

export interface ShopPractice {
  id: string;
  name: string;
  onboarded: boolean;
  services: ShopService[];
}

/** What happens to the organisation's books when it buys: a paid bill, or why not. */
export type BillsNotice = "recorded" | "disabled" | "no_accounting";

export interface Shop {
  organisation: string;
  can_buy: boolean;
  bills: BillsNotice;
  practices: ShopPractice[];
}

export interface ShopServiceDetail extends ShopService {
  deliverables: { key: string; label: string; kind: string }[];
  practice: { id: string; name: string; onboarded: boolean };
  letter_required: boolean;
  can_buy: boolean;
  bills: BillsNotice;
}

export type PurchaseStatus = "open" | "processing" | "fulfilled" | "failed" | "expired";

export interface Purchase {
  id: string;
  created_at: string;
  service: { id: string; name: string };
  practice: { id: string; name: string };
  status: PurchaseStatus;
  status_label: string;
  subtotal: string;
  tax_lines: TaxLine[];
  tax_total: string;
  total: string;
  currency: string;
  failure_message: string;
  fulfilled_at: string | null;
  expires_at: string | null;
  checkout_url: string;
  invoice_number: string;
  bill: { outcome: "" | BillsNotice; number: string; id: string | null };
  engagement: { id: string; number: string; status: string } | null;
}

export interface Refusal {
  detail?: string;
  code?: string;
  quote?: Quote;
}

export const shopUrl = (org: string, suffix = "") =>
  `/api/v1/o/${org}/portal/services${suffix ? `/${suffix}` : ""}`;

export const getShop = (org: string): Promise<ApiResult<Shop & Refusal>> =>
  apiRequest<Shop & Refusal>(shopUrl(org));

export const getService = (
  org: string,
  id: string,
): Promise<ApiResult<ShopServiceDetail & Refusal>> =>
  apiRequest<ShopServiceDetail & Refusal>(shopUrl(org, id));

export const buy = (
  org: string,
  id: string,
  expectedTotal: string,
): Promise<ApiResult<{ purchase: Purchase; checkout_url: string } & Refusal>> =>
  apiRequest(shopUrl(org, `${id}/buy`), {
    method: "POST",
    body: { expected_total: expectedTotal },
  });

export const getPurchases = (
  org: string,
): Promise<ApiResult<{ count: number; purchases: Purchase[] } & Refusal>> =>
  apiRequest(shopUrl(org, "purchases"));

export const getPurchase = (org: string, id: string): Promise<ApiResult<Purchase & Refusal>> =>
  apiRequest<Purchase & Refusal>(shopUrl(org, `purchases/${id}`));

/** Hrefs of the portal's shop pages. */
export const shopHref = (org: string) => `/o/${org}/portal/services`;
export const serviceHref = (org: string, id: string) => `${shopHref(org)}/${id}`;
export const purchaseHref = (org: string, id: string) => `${shopHref(org)}/purchases/${id}`;
