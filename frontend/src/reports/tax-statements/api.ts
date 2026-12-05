/**
 * Client for the tax-purpose statements API (K-08-T11), `/api/v1/o/<org>/reports/tax-statements/
 * {is,bs}?tax_year=&view=`. Every call resolves (never throws on an HTTP error). Shapes mirror
 * `backend/numo9/corptax/statements_api.py` and `statement_builder.py`; amounts are strings with
 * two decimals.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { ReportBody, ReportRowData, Refusal } from "../api";

export type StatementKind = "income-statement" | "balance-sheet";
export type StatementView = "tax" | "side_by_side";

export const KIND_PATH: Record<StatementKind, "is" | "bs"> = {
  "income-statement": "is",
  "balance-sheet": "bs",
};

export interface TaxPart {
  income: string | null;
  rate: string | null;
  tax: string | null;
}

export interface TaxLine {
  tax_year: number;
  status: "confirmed" | "draft" | "none";
  amount: string;
  version: number | null;
  federal_tax: string;
  provincial_tax: string;
  net_income_for_tax: string | null;
  loss_applied: string;
  loss_created: string;
  taxable_income: string;
  paid: string;
  current_tax_payable: string;
  due_date: string | null;
  federal: { small_business?: TaxPart; general?: TaxPart; total?: string | null };
  provinces: {
    province: string;
    percent: string;
    allocated_income: string;
    small_business: TaxPart;
    general: TaxPart;
    total: string;
  }[];
  confirmed_at: string | null;
  confirmed_by: string | null;
  computed_at: string | null;
  stale: boolean;
  stale_reasons: string[];
}

export interface Explanation {
  category: string;
  label: string;
  text: string;
  amount: string;
  schedule1_line?: string;
}

export interface StatementJournal {
  entry: string;
  number: number | string | null;
  date: string;
  journal_type: string;
  narration: string;
  book: string;
  amount: string;
  category: { key: string; name: string } | null;
}

/** A statement row; its drill names the book of each column (none on an adjustment). */
export interface TaxStatementRow extends Omit<ReportRowData, "drill"> {
  drill: Record<string, unknown> | null;
}

export interface AdjustmentGroup {
  key: string;
  label: string;
  schedule1_line: string;
  kind: "addition" | "deduction";
  amount: string;
  journals: StatementJournal[];
  accounts: Record<string, string>;
  explanation: string;
}

export interface LossRow {
  loss_year: number;
  created: string;
  applied: string;
  remaining: string;
  expires: number;
  usable: boolean;
  pending: boolean;
}

export interface UccReconciliation {
  accounting_nbv: string;
  book_amortization_removed: string;
  cca_claimed: string;
  tax_carrying_amount: string;
  ucc_total: string;
  difference: string;
  classes: {
    class_no: string;
    label: string;
    opening_ucc: string;
    additions: string;
    dispositions: string;
    claim: string;
    closing_ucc: string;
  }[];
  claim_posted: boolean;
  claim_total: string;
}

export interface StatementAlert {
  code: string;
  level: "error" | "warning" | "info";
  message: string;
}

export interface TaxStatementBody extends Omit<ReportBody, "alerts" | "rows" | "totals"> {
  rows: TaxStatementRow[];
  totals: TaxStatementRow[];
  alerts: StatementAlert[];
  tax_year: { year: number; start: string; end: string; days: number; is_short: boolean };
  tax_line: TaxLine;
  stale: {
    stale: boolean;
    reasons: { code: string; text: string }[];
    version: number | null;
    status: string;
  };
  explanations: Record<string, Explanation[]>;
  loss_carry_forward: { tax_year: number; rows: LossRow[]; available: string };
  links: { computation: string; cca: string };
  reconciled: boolean;
  adjustments?: AdjustmentGroup[];
  schedule1?: {
    accounting_net_income: string;
    total_additions: string;
    total_deductions: string;
    tax_net_income: string;
    reconciled: boolean;
  };
  income_tax?: {
    payable_account: { code: string; name: string } | null;
    current_year: string;
    earlier_years: string;
  };
  ucc_reconciliation?: UccReconciliation;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/reports/tax-statements`;

function query(year: number, view: StatementView, extra: Record<string, string> = {}): string {
  return new URLSearchParams({ tax_year: String(year), view, ...extra }).toString();
}

export const taxStatementsApi = {
  get: (
    org: string,
    kind: StatementKind,
    year: number,
    view: StatementView,
  ): Promise<ApiResult<TaxStatementBody & Refusal>> =>
    apiRequest(`${base(org)}/${KIND_PATH[kind]}?${query(year, view)}`),
};

/** The statement as a file (K-08-T13): the same figures as the screen. */
export const statementExportUrl = (
  org: string,
  kind: StatementKind,
  year: number,
  view: StatementView,
  file: "pdf" | "xlsx",
) => `${base(org)}/${KIND_PATH[kind]}/export?${query(year, view, { file })}`;

export const statementUrl = (
  org: string,
  kind: StatementKind,
  year: number,
  view: StatementView = "tax",
) =>
  `/o/${org}/reports/tax-statements/${kind}/${year}${view === "tax" ? "" : "?view=side_by_side"}`;
