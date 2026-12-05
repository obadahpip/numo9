/**
 * Client for the bill's pay now or later figures and the invoice's accrued interest (FN-04-T14):
 * `GET /api/v1/o/<org>/finance/bills/<id>/cost-of-forgoing` (FN-04-T05) and
 * `GET …/finance/invoices/<id>/interest-accrued`. Every call resolves.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface CostOfForgoing {
  bill: { id: string };
  state: "open" | "captured" | "missed" | "none";
  currency: string;
  discount_pct: string;
  discount_days: number;
  net_days: number | null;
  bill_date: string;
  discount_until: string | null;
  due_date: string | null;
  amount_due: string;
  discount: string;
  pay_now: string | null;
  pay_later: string | null;
  extra_days: number | null;
  days_left: number | null;
  captured_on: string | null;
  annual_cost: string | null;
  annual_cost_pct: string | null;
  formula: {
    key: string;
    version: number;
    scope: string;
    is_default: boolean;
    expression: string;
    inputs: Record<string, string>;
  } | null;
}

export interface InterestAccrued {
  invoice: { id: string };
  as_at: string;
  overdue: boolean;
  accrued: string;
  currency: string;
  skipped?: string | null;
  calculation?: { start: string; end: string; days: number; balance: string } | null;
  terms?: { rate_pct: string; period: "month" | "year" } | null;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/finance`;

export const bannerApi = {
  costOfForgoing: (org: string, bill: string): Promise<ApiResult<CostOfForgoing>> =>
    apiRequest<CostOfForgoing>(`${base(org)}/bills/${encodeURIComponent(bill)}/cost-of-forgoing`),
  interestAccrued: (org: string, invoice: string): Promise<ApiResult<InterestAccrued>> =>
    apiRequest<InterestAccrued>(
      `${base(org)}/invoices/${encodeURIComponent(invoice)}/interest-accrued`,
    ),
};
