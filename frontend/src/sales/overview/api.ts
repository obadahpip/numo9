/**
 * Sales overview API client (D-09-T05): `GET /api/v1/o/<org>/sales/overview?section=…` — each card
 * of the screen asks for its own section, so it loads, fails and retries on its own (D-09-T10).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { InvoiceTab } from "../invoices/api";

export type SalesOverviewSection = "tiles" | "aging" | "customers" | "quotes";

export interface SalesTile {
  key: Extract<InvoiceTab, "draft" | "awaiting_approval" | "awaiting_payment" | "overdue">;
  label: string;
  count: number;
  amount: string;
  href: string;
}

export interface SalesAgingBucket {
  key: string;
  label: string;
  count: number;
  amount: string;
}

export interface TopCustomer {
  id: string;
  name: string;
  owed: string;
  overdue: string;
  invoices: number;
}

export type QuoteStatus =
  "draft" | "sent" | "viewed" | "accepted" | "declined" | "expired" | "invoiced";

export interface QuoteStatusRow {
  key: QuoteStatus;
  label: string;
  count: number;
  amount: string;
}

export interface SalesOverview {
  as_of: string;
  tiles?: SalesTile[];
  aging?: SalesAgingBucket[];
  top_customers?: TopCustomer[];
  /** `null` in the whole overview when quotes aren't in the package or the role. */
  quotes?: QuoteStatusRow[] | null;
}

export const salesOverviewApi = {
  get: (
    org: string,
    section: SalesOverviewSection,
    headers: Record<string, string> = {},
  ): Promise<ApiResult<SalesOverview>> =>
    apiRequest(`/api/v1/o/${encodeURIComponent(org)}/sales/overview?section=${section}`, {
      headers,
    }),
};
