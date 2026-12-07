/** Client of the practice's service sales (P-03-T10): `GET /api/v1/practice/service-sales`. */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { PurchaseStatus } from "@/portal-services/api";

export interface Sale {
  id: string;
  created_at: string;
  organisation: { id: string; name: string };
  service: { id: string; name: string };
  total: string;
  currency: string;
  status: PurchaseStatus;
  status_label: string;
  failure_message: string;
  invoice: { number: string; href: string | null } | null;
  engagement: { number: string; href: string } | null;
  bill: {
    outcome: "" | "recorded" | "disabled" | "no_accounting";
    number: string;
    href: string | null;
  };
}

export interface Sales {
  practice: { id: string; name: string };
  count: number;
  sales: Sale[];
}

export const SALES_URL = "/api/v1/practice/service-sales";

export function getSales(practice: string, status = ""): Promise<ApiResult<Sales>> {
  const query = new URLSearchParams({ practice });
  if (status) query.set("status", status);
  return apiRequest<Sales>(`${SALES_URL}?${query.toString()}`);
}
