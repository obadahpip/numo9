/**
 * Client for the loans API (FN-01-T11), under `/api/v1/o/<org>/finance/loans`. Every call
 * resolves (never throws on an HTTP error). Shapes mirror `summary` / `detail` in
 * backend/numo9/finance/api.py.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type LoanType =
  | "vehicle"
  | "equipment"
  | "term"
  | "line_of_credit"
  | "shareholder"
  | "lease_financing"
  | "mortgage";
export type LoanDirection = "borrowed" | "lent";
export type LoanStatus = "draft" | "active" | "paid_off" | "refinanced" | "written_off";
export type Compounding = "monthly" | "semi_annual" | "annual" | "daily" | "simple";
export type PaymentFrequency =
  "weekly" | "bi_weekly" | "semi_monthly" | "monthly" | "quarterly" | "annual";
export type PaymentType = "blended" | "fixed_principal" | "interest_only" | "custom";
export type RateChangeBasis = "next_period" | "split_by_days";

export const LOAN_TYPES: readonly LoanType[] = [
  "vehicle",
  "equipment",
  "term",
  "line_of_credit",
  "shareholder",
  "mortgage",
  "lease_financing",
];
export const LOAN_STATUSES: readonly LoanStatus[] = [
  "draft",
  "active",
  "paid_off",
  "refinanced",
  "written_off",
];
export const COMPOUNDINGS: readonly Compounding[] = [
  "monthly",
  "semi_annual",
  "annual",
  "daily",
  "simple",
];
export const FREQUENCIES: readonly PaymentFrequency[] = [
  "weekly",
  "bi_weekly",
  "semi_monthly",
  "monthly",
  "quarterly",
  "annual",
];
export const PAYMENT_TYPES: readonly PaymentType[] = [
  "blended",
  "fixed_principal",
  "interest_only",
  "custom",
];

export interface Ref {
  id: string;
  name: string;
  code?: string;
}

/** A row of the loans list. */
export interface LoanRow {
  id: string;
  label: string;
  name: string;
  type: LoanType;
  direction: LoanDirection;
  contact: Ref | null;
  reference: string;
  currency: string;
  principal: string;
  nominal_annual_rate: string;
  rate_type: "fixed" | "variable";
  payment_frequency: PaymentFrequency;
  term_months: number | null;
  /** What is still owed (borrowed) or owed to the organisation (lent). */
  balance: string;
  next_payment_date: string | null;
  status: LoanStatus;
  is_revolving: boolean;
  is_existing: boolean;
  archived: boolean;
  updated_at: string;
}

export interface JournalRef {
  id: string;
  number: number | null;
  date: string;
  status: string;
}

export interface Loan extends LoanRow {
  compounding: Compounding;
  amortisation_months: number | null;
  payment_type: PaymentType;
  payment_amount: string | null;
  balloon_amount: string | null;
  disbursement_date: string | null;
  first_payment_date: string | null;
  roll_to_business_day: boolean;
  rate_change_basis: RateChangeBasis;
  security_note: string;
  daily_balance_basis: boolean;
  loan_account: Ref | null;
  interest_account: Ref | null;
  accrued_interest_account: Ref | null;
  bank_account: Ref | null;
  is_shareholder_loan: boolean;
  number_of_payments: number | null;
  terms_locked: boolean;
  allowed_statuses: LoanStatus[];
  status_reason: string;
  disbursement: { entry: JournalRef | null; linked: boolean; account: Ref | null };
  opening: {
    balance: string | null;
    as_of: string | null;
    next_payment_date: string | null;
    remaining_payments: number | null;
    source: "" | "conversion" | "posted" | "linked";
    entry: JournalRef | null;
  };
  fees: { id: string; description: string; amount: string; treatment: string; date: string }[];
  financed_asset: { id: string; label: string } | null;
  assets_available: boolean;
  documents_count: number;
  archived_at: string | null;
  created_at: string;
}

export interface LoanListPage {
  results: LoanRow[];
  count: number;
  next_offset: number | null;
  status_counts: Record<LoanStatus, number>;
}

export interface LoanListQuery {
  q?: string;
  statuses?: readonly LoanStatus[];
  types?: readonly LoanType[];
  direction?: LoanDirection | null;
  archived?: "false" | "true" | "all";
  ordering?: string;
  limit?: number;
  offset?: number;
}

/** What a loan is saved with (`LoanWriteSerializer`). */
export interface LoanInput {
  type?: LoanType;
  direction?: LoanDirection;
  contact?: string | null;
  reference?: string;
  name?: string;
  currency?: string;
  principal?: string | null;
  /** "6.99", "6.99%" or "0.0699" — the server stores the percentage. */
  nominal_annual_rate?: string;
  rate_type?: "fixed" | "variable";
  compounding?: Compounding;
  payment_frequency?: PaymentFrequency;
  term_months?: number | null;
  amortisation_months?: number | null;
  payment_type?: PaymentType;
  payment_amount?: string | null;
  balloon_amount?: string | null;
  disbursement_date?: string | null;
  first_payment_date?: string | null;
  roll_to_business_day?: boolean;
  rate_change_basis?: RateChangeBasis;
  security_note?: string;
  is_revolving?: boolean;
  daily_balance_basis?: boolean;
  loan_account?: string | null;
  interest_account?: string | null;
  accrued_interest_account?: string | null;
  bank_account?: string | null;
  /** Create and link the proposed accounts on save (the preview's confirm). */
  provision_accounts?: boolean;
}

/** An account a loan uses or would create (FN-01-T06). */
export interface LoanAccountProposal {
  role: "parent" | "loan" | "interest" | "accrued_interest";
  action: "existing" | "create";
  code: string;
  name: string;
  gifi: string;
  subtype: string;
  parent_code: string;
  account: string | null;
}

export interface LoanAccountPreview {
  accounts: LoanAccountProposal[];
  needs_confirmation: boolean;
}

/** Refusals: `{field: [message]}` (400) or `{code, detail}` (409). */
export interface LoanRefusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

export interface OpeningInput {
  balance: string;
  as_of: string;
  next_payment_date?: string | null;
  remaining_payments?: number | null;
  offset_account?: string | null;
  entry?: string | null;
  reason?: string;
}

const enc = encodeURIComponent;
const base = (org: string) => `/api/v1/o/${enc(org)}/finance/loans`;

export function loanUrl(org: string, id: string): string {
  return `/o/${org}/finance/loans/${id}`;
}

export function loanListUrl(org: string, query: LoanListQuery = {}): string {
  const params = new URLSearchParams();
  if (query.q?.trim()) params.set("q", query.q.trim());
  if (query.statuses?.length) params.set("status", query.statuses.join(","));
  if (query.types?.length) params.set("type", query.types.join(","));
  if (query.direction) params.set("direction", query.direction);
  if (query.archived && query.archived !== "false") params.set("archived", query.archived);
  if (query.ordering && query.ordering !== "-created_at") params.set("ordering", query.ordering);
  if (query.limit) params.set("limit", String(query.limit));
  if (query.offset) params.set("offset", String(query.offset));
  const text = params.toString();
  return text ? `${base(org)}?${text}` : base(org);
}

export const loansApi = {
  list: (org: string, query: LoanListQuery = {}): Promise<ApiResult<LoanListPage>> =>
    apiRequest(loanListUrl(org, query)),
  get: (org: string, id: string): Promise<ApiResult<Loan>> => apiRequest(`${base(org)}/${enc(id)}`),
  create: (org: string, body: LoanInput): Promise<ApiResult<Loan & LoanRefusal>> =>
    apiRequest(base(org), { method: "POST", body }),
  update: (org: string, id: string, body: LoanInput): Promise<ApiResult<Loan & LoanRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}`, { method: "PATCH", body }),
  accountPreview: (org: string, body: LoanInput): Promise<ApiResult<LoanAccountPreview>> =>
    apiRequest(`${base(org)}/account-preview`, { method: "POST", body }),
  confirmAccounts: (org: string, id: string): Promise<ApiResult<Loan & LoanRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/accounts`, { method: "POST" }),
  activate: (
    org: string,
    id: string,
    body: { disburse?: boolean; account?: string | null } = {},
  ): Promise<ApiResult<Loan & LoanRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/activate`, { method: "POST", body }),
  opening: (org: string, id: string, body: OpeningInput): Promise<ApiResult<Loan & LoanRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/opening-balance`, { method: "POST", body }),
  addEvent: (
    org: string,
    id: string,
    body: Record<string, string | null>,
  ): Promise<ApiResult<{ results: unknown[] } & LoanRefusal>> =>
    apiRequest(`${base(org)}/${enc(id)}/events`, { method: "POST", body }),
};
