/**
 * Finance reports client (FN-05-T12): the tax-adjustment suggestion of the interest report,
 * `GET` / `POST /api/v1/o/<org>/finance/tax-adjustments/penalty-interest` — shapes mirror
 * `backend/numo9/finance/reports/tax_adjustments.py` (`Suggestion.as_dict`).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import { queryString } from "../api";

/** The K-01 report ids of the finance reports (FN-05-T11). */
export const FINANCE_CATEGORY = "finance";
export const INTEREST_REPORT = "interest_by_loan";

export interface SuggestionLine {
  account: string;
  debit: string;
  credit: string;
  book: "tax";
  tax_category?: string;
}

export interface PenaltySuggestion {
  kind: "penalty_interest";
  date_from: string;
  date_to: string;
  amount: string;
  bills: { bill: string; supplier: string; amount: string }[];
  account: string | null;
  category: string;
  schedule1_line: string;
  lines: SuggestionLine[];
  existing: { id: string; number: number | null; status: string; date: string } | null;
  journal_url?: string;
}

export interface Period {
  date_from: string;
  date_to: string;
}

const url = (org: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/finance/tax-adjustments/penalty-interest`;

export const financeReportsApi = {
  penalty: (org: string, period: Period): Promise<ApiResult<PenaltySuggestion>> =>
    apiRequest(`${url(org)}${queryString({ ...period })}`),
  createDraft: (
    org: string,
    period: Period,
  ): Promise<ApiResult<PenaltySuggestion & { code?: string; detail?: string }>> =>
    apiRequest(url(org), { method: "POST", body: { ...period } }),
};

/** The loan a finance-report figure belongs to (`drill.loan`, FN-05-T11), or null. */
export function loanOf(drill: Record<string, unknown> | null | undefined): string | null {
  const loan = drill?.loan;
  return typeof loan === "string" && loan ? loan : null;
}

/** The schedule lines of a drill range: paid on a date in `from` … `to` (all when no range). */
export function linesInRange<T extends { date: string }>(
  lines: T[],
  range: { from?: string; to?: string },
): T[] {
  return lines.filter(
    (line) => (!range.from || line.date >= range.from) && (!range.to || line.date <= range.to),
  );
}
