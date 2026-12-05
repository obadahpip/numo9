/**
 * Client for the Credit terms & interest screen and the interest run (FN-04-T15), on the
 * FN-04-T12 endpoints under `/api/v1/o/<org>/finance/`: discount analytics, interest charged,
 * supplier interest, the export URL, the run preview and the run itself. Every call resolves.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface Period {
  date_from: string;
  date_to: string;
}

export interface DiscountGroup {
  key: string;
  label: string;
  captured_count: number;
  captured: string;
  missed_count: number;
  missed: string;
  share: string | null;
}

export interface DiscountAnalytics extends Period {
  side: "purchase" | "sales";
  group_by: "contact" | "month";
  groups: DiscountGroup[];
  captured: string;
  captured_count: number;
  missed: string;
  missed_count: number;
  share: string | null;
  tieout: { gl_discount: string; gl_tax_share: string; difference: string };
}

export interface InterestGroup {
  key: string;
  label: string;
  documents: number;
  items: number;
  amount: string;
  non_deductible: string;
}

export interface InterestAnalytics extends Period {
  kind: "charged" | "received";
  groups: InterestGroup[];
  total: string;
  documents: number;
  items: number;
  non_deductible: string;
  tieout: {
    accounts: { id: string; code: string; name: string }[];
    gl: string;
    difference: string;
  };
}

export interface RunLine {
  invoice: { id: string; number: string };
  currency: string;
  due_date: string | null;
  balance: string;
  terms: { rate_pct: string; period: "month" | "year"; method: string } | null;
  calculation: {
    start: string;
    end: string;
    days: number;
    balance: string;
    amount: string;
    minimum_applied: boolean;
  } | null;
  amount: string;
  skipped: string | null;
  contact?: { id: string; name: string };
}

export interface RunPreview {
  as_at: string;
  account: { id: string; code: string; name: string } | null;
  tax_code: string;
  total: string;
  charges: {
    contact: { id: string; name: string };
    currency: string;
    total: string;
    lines: RunLine[];
  }[];
  skipped: RunLine[];
}

export interface RunResult {
  as_at: string;
  total: string;
  invoices: {
    id: string;
    number: string;
    status: string;
    contact: string;
    currency: string;
    total: string;
    url: string;
  }[];
}

export interface Refusal {
  code?: string;
  detail?: string;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/finance`;
const qs = (params: Record<string, string>) => new URLSearchParams(params).toString();

export type Tab = "captured" | "missed" | "charged" | "received";

export const screenApi = {
  discounts: (
    org: string,
    period: Period,
    side: string,
    groupBy: string,
  ): Promise<ApiResult<DiscountAnalytics>> =>
    apiRequest<DiscountAnalytics>(
      `${base(org)}/discounts/analytics?${qs({ ...period, side, group_by: groupBy })}`,
    ),
  charged: (org: string, period: Period): Promise<ApiResult<InterestAnalytics>> =>
    apiRequest<InterestAnalytics>(`${base(org)}/terms-interest/charged?${qs({ ...period })}`),
  received: (org: string, period: Period): Promise<ApiResult<InterestAnalytics>> =>
    apiRequest<InterestAnalytics>(`${base(org)}/supplier-interest?${qs({ ...period })}`),
  exportUrl: (
    org: string,
    tab: Tab,
    format: "csv" | "xlsx",
    period: Period,
    side: string,
    groupBy: string,
  ): string =>
    `${base(org)}/credit-terms/export?${qs({ ...period, tab, export: format, side, group_by: groupBy })}`,
  preview: (org: string, asAt: string): Promise<ApiResult<RunPreview>> =>
    apiRequest<RunPreview>(`${base(org)}/terms-interest/runs/preview?${qs({ as_at: asAt })}`),
  run: (
    org: string,
    body: { as_at: string; expected_total: string; drafts: boolean },
  ): Promise<ApiResult<RunResult>> =>
    apiRequest<RunResult>(`${base(org)}/terms-interest/runs`, { method: "POST", body }),
};
