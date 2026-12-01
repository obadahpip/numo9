/**
 * Client for the automatic loan posting API (FN-03-T13), under `/api/v1/o/<org>/finance/`.
 * Every call resolves (never throws on an HTTP error). Shapes mirror
 * `backend/numo9/finance/posting_api.py`, `bank_match.py` and `lender_statements.py`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type PostingMode = "auto" | "bank_match" | "manual";
export type PostingKind = "payment" | "accrual" | "statement_interest";
export type PostingStatus = "posted" | "held" | "overdue";
export type PostingSource = "scheduler" | "manual" | "bank_match" | "statement";

export interface JournalLink {
  id: string;
  number: number | null;
  label: string;
  date: string;
  status: string;
}

export interface Posting {
  id: string;
  kind: PostingKind;
  status: PostingStatus;
  source: PostingSource;
  n: number | null;
  version: number | null;
  date: string;
  payment: string;
  principal: string;
  interest: string;
  extra: string;
  fee: string;
  variance: string;
  calculated_interest: string | null;
  period_start: string | null;
  period_end: string | null;
  reverse_on: string | null;
  hold_code: string;
  hold_message: string;
  entry: JournalLink | null;
  reversal: JournalLink | null;
  statement_line: string | null;
  bank_transaction: string | null;
  days_overdue?: number;
}

export interface UpcomingLine {
  n: number;
  date: string;
  payment: string;
  interest: string;
  principal: string;
  extra: string;
  closing: string;
  status: string;
  days_until: number;
}

export interface PostingSettings {
  posting_mode: PostingMode;
  overdue_grace_days: number;
  late_fee_amount: string | null;
}

export interface Tieout {
  ledger: string;
  schedule: string;
  difference: string;
  last_posted: number | null;
  account: string | null;
}

export interface Postings {
  loan: {
    id: string;
    label: string;
    status: string;
    direction: string;
    is_revolving: boolean;
  } & PostingSettings;
  settings: { accrue_loan_interest: boolean };
  tieout: Tieout | null;
  as_of: string;
  count: number;
  overdue: Posting[];
  held: Posting[];
  upcoming: UpcomingLine[];
  posted: Posting[];
}

export interface PreviewLine {
  account: { id: string; code: string; name: string };
  debit: string;
  credit: string;
}

export interface BankLineRef {
  kind: "statement_line" | "bank_transaction";
  id: string;
  bank_account: string;
  date: string;
  amount: string;
  direction: "in" | "out";
  payee: string;
  description: string;
  reference: string;
}

export interface LoanSuggestion {
  loan: { id: string; label: string; reference: string; direction: string };
  payment: {
    n: number;
    count: number;
    date: string;
    payment: string;
    interest: string;
    principal: string;
    closing: string;
    status: string;
    late_fee: string;
  };
  bank_line: BankLineRef;
  score: number;
  days: number;
  reasons: { amount: number; date: number; contact: number; reference: number };
  difference: string;
  preview: PreviewLine[];
}

export type DifferenceChoice = "extra" | "fee" | "variance";

export interface ConfirmInput {
  n: number;
  statement_line?: string;
  bank_transaction?: string;
  difference?: DifferenceChoice | null;
  variance_account?: string | null;
}

export interface Confirmation {
  posting: Posting;
  difference: string;
  choice: string;
  version: number | null;
}

export type Figure = "payment" | "interest" | "principal" | "balance";

export interface MatchedRow {
  row: number;
  date: string;
  lender: Record<Figure, string | null>;
  schedule: (Record<Figure, string | null> & { n: number; date: string }) | null;
  differences: { figure: Figure; lender: string; schedule: string; difference: string }[];
  message: string;
}

export interface StatementMatch {
  rows: MatchedRow[];
  differences: number;
  not_in_schedule: number[];
  not_on_statement: { n: number; date: string; payment: string }[];
  summary: string;
}

export interface LenderStatement {
  id: string;
  source: "csv" | "xlsx" | "manual";
  file_name: string;
  statement_date: string;
  created_at: string | null;
  reviewed_at: string | null;
}

export interface StatementResult {
  statement: LenderStatement | null;
  match: StatementMatch | null;
}

export interface TypedRow {
  date: string;
  payment?: string;
  interest?: string;
  principal?: string;
  balance?: string;
}

/** Refusals: `{code, detail}` (409 / 400) or `{field: [message]}` (400). */
export interface PostingRefusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
const finance = (org: string) => `/api/v1/o/${enc(org)}/finance`;
const loan = (org: string, id: string) => `${finance(org)}/loans/${enc(id)}`;

export const postingsApi = {
  get: (org: string, id: string): Promise<ApiResult<Postings & PostingRefusal>> =>
    apiRequest(`${loan(org, id)}/postings`),
  settings: (
    org: string,
    id: string,
    body: Partial<PostingSettings>,
  ): Promise<ApiResult<PostingSettings & PostingRefusal>> =>
    apiRequest(`${loan(org, id)}/posting-settings`, { method: "PATCH", body }),
  postLine: (
    org: string,
    id: string,
    n: number,
  ): Promise<ApiResult<Posting & PostingRefusal & { posting?: Posting }>> =>
    apiRequest(`${loan(org, id)}/post-line`, { method: "POST", body: { n } }),
  loanSuggestions: (org: string, id: string): Promise<ApiResult<{ results: LoanSuggestion[] }>> =>
    apiRequest(`${loan(org, id)}/bank-suggestions`),
  lineSuggestions: (
    org: string,
    line: { statementLine?: string; bankTransaction?: string },
  ): Promise<ApiResult<{ results: LoanSuggestion[] }>> => {
    const search = new URLSearchParams();
    if (line.statementLine) search.set("statement_line", line.statementLine);
    if (line.bankTransaction) search.set("bank_transaction", line.bankTransaction);
    return apiRequest(`${finance(org)}/bank-suggestions?${search.toString()}`);
  },
  confirm: (
    org: string,
    id: string,
    body: ConfirmInput,
  ): Promise<ApiResult<Confirmation & PostingRefusal>> =>
    apiRequest(`${loan(org, id)}/confirm-bank-match`, { method: "POST", body }),
  statement: (org: string, id: string): Promise<ApiResult<StatementResult>> =>
    apiRequest(`${loan(org, id)}/statement-match`),
  uploadStatement: (
    org: string,
    id: string,
    file: File,
  ): Promise<ApiResult<StatementResult & PostingRefusal>> => {
    const form = new FormData();
    form.append("file", file);
    return apiRequest(`${loan(org, id)}/statement-match`, { method: "POST", body: form });
  },
  typeStatement: (
    org: string,
    id: string,
    rows: TypedRow[],
  ): Promise<ApiResult<StatementResult & PostingRefusal>> =>
    apiRequest(`${loan(org, id)}/statement-match`, { method: "POST", body: { rows } }),
  reviewed: (
    org: string,
    id: string,
    statement: string,
  ): Promise<ApiResult<LenderStatement & PostingRefusal>> =>
    apiRequest(`${loan(org, id)}/statement-match`, { method: "PATCH", body: { statement } }),
};
