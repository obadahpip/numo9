/**
 * Book reconciliation API (K-07-T14): `GET /api/v1/o/<org>/reports/book-reconciliation` — the
 * Book Reconciliation by account with its causing journals (K-07-T11) and the Schedule 1-style
 * NI reconciliation (K-07-T12).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import { queryString } from "../api";

export interface BookCause {
  entry: string;
  number: string | null;
  date: string;
  journal_type: string;
  narration: string;
  book: "accounting" | "tax";
  amount: string;
  category: { key: string; name: string } | null;
}

export interface BookAccountRow {
  account: { id: string; code: string; name: string; type: string };
  section: "profit_and_loss" | "balance_sheet";
  accounting: string;
  accounting_only: string;
  tax_only: string;
  tax: string;
  difference: string;
  causes: BookCause[];
}

export interface ScheduleLine {
  key: string;
  label: string;
  schedule1_line: string;
  amount: string;
}

export interface BookReconciliation {
  date_from: string;
  date_to: string;
  reconciled: boolean;
  summary: {
    accounting_net_income: string;
    adjustments: string;
    tax_net_income: string;
    difference: string;
    reconciled: boolean;
  };
  accounts: BookAccountRow[];
  schedule1: {
    accounting_net_income: string;
    additions: ScheduleLine[];
    total_additions: string;
    deductions: ScheduleLine[];
    total_deductions: string;
    tax_net_income: string;
    difference: string;
    reconciled: boolean;
  };
}

export const booksApi = {
  reconciliation: (
    org: string,
    params: { date_from?: string; date_to?: string },
  ): Promise<ApiResult<BookReconciliation>> =>
    apiRequest(
      `/api/v1/o/${encodeURIComponent(org)}/reports/book-reconciliation${queryString(params)}`,
    ),
};
