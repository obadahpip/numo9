/**
 * Client for the corporate tax API (G-08-T14), under `/api/v1/o/<org>/tax/corporate/`. Every
 * call resolves (never throws on an HTTP error). Shapes mirror `backend/numo9/corptax/api.py` and
 * the step results of `backend/numo9/corptax/steps.py`; amounts are strings with two decimals.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface Person {
  name: string;
}

export interface JournalRef {
  id: string;
  number: number | string | null;
}

export interface CauseJournal {
  entry: string;
  number: number | string | null;
  date: string;
  narration: string;
  amount: string;
}

export interface Adjustment {
  key: string;
  label: string;
  schedule1_line: string;
  kind: "addition" | "deduction";
  amount: string;
  source: "schedule1" | "cca_pending";
  journals: CauseJournal[];
}

export interface RateDetail {
  jurisdiction: string;
  rate_type: string;
  percent: string;
  business_limit: string | null;
  segments: { rate: string; start: string; end: string; days: number; rate_id: number }[];
}

export interface TaxPart {
  income: string;
  rate: string;
  tax: string;
  rate_detail: RateDetail;
}

export interface ProvinceStep {
  province: string;
  percent: string;
  allocated_income: string;
  business_limit: string;
  small_business: TaxPart;
  general: TaxPart;
  total: string;
}

export interface Steps {
  year: { start: string; end: string; days: number; is_short: boolean };
  income: {
    accounting_net_income: string;
    additions: Adjustment[];
    deductions: Adjustment[];
    total_additions: string;
    total_deductions: string;
    net_income_for_tax: string;
  };
  loss: {
    available: { loss_year: number; remaining: string; last_year: number }[];
    expired: { loss_year: number; remaining: string; last_year: number }[];
    total_available: string;
    requested: string | null;
    maximum: string;
    applied: string;
    allocation: { loss_year: number; amount: string }[];
    loss_created: string;
    taxable_income: string;
  };
  federal: {
    ccpc: boolean;
    terms: { share: string; reduction: string; days: number; is_short: boolean; fraction: string };
    base_limit: string | null;
    business_limit: string;
    small_business: TaxPart;
    general: TaxPart;
    total: string;
  };
  provincial: { provinces: ProvinceStep[]; total: string };
  balance: {
    federal: string;
    provincial: string;
    total_tax: string;
    payments: { paid_on: string; amount: string; reference: string; source: string }[];
    paid: string;
    balance: string;
    position: "owing" | "refund" | "nil";
    due_date: string;
    due_months: number;
  };
  instalments: {
    required: boolean;
    frequency: "monthly" | "quarterly" | "none";
    basis: string;
    threshold: string;
    schedule: { due_date: string; amount: string }[];
    total: string;
  };
  warnings: { code: string; message: string }[];
}

export interface Inputs {
  profile: {
    ccpc: boolean;
    business_limit_share: string;
    business_limit_reduction: string;
    associated_group_note: string;
    allocations: { province: string; percent: string }[];
  };
  loss_to_apply: string | null;
  [key: string]: unknown;
}

export type Totals = Record<
  | "net_income_for_tax"
  | "taxable_income"
  | "federal_tax"
  | "provincial_tax"
  | "total_tax"
  | "paid"
  | "balance"
  | "loss_created",
  string
>;

export interface Version {
  number: number;
  status: "draft" | "confirmed";
  status_label: string;
  computed_at: string;
  computed_by: Person | null;
  confirmed_at: string | null;
  confirmed_by: Person | null;
  provision_journal: JournalRef | null;
  provision_amount: string;
  totals: Totals;
  steps?: Steps;
  inputs?: Inputs;
}

export interface DiffRow {
  key: string;
  step: string;
  label: string;
  old: string;
  new: string;
  change: string;
}

export interface Diff {
  from: number | null;
  to: number;
  changes: DiffRow[];
  inputs: { key: string; old: unknown; new: unknown }[];
}

export interface PreviewLine {
  account: { id: string; code: string; name: string } | null;
  category: string | null;
  book: string;
  debit: string;
  credit: string;
}

export interface Preview {
  version: number;
  date: string;
  journal_type: string;
  book: string;
  total_tax: string;
  previous_total: string;
  amount: string;
  lines: PreviewLine[];
  posts_nothing: boolean;
  accounts_missing: boolean;
}

export interface Computation {
  tax_year: number;
  computed: boolean;
  year?: { start: string; end: string };
  loss_to_apply?: string | null;
  stale?: boolean;
  stale_reasons?: ("ledger" | "cca" | "marked")[];
  checked_at?: string | null;
  label: "estimate" | "confirmed";
  version: Version | null;
  confirmed?: Version | null;
  changes_since_confirmed?: Diff | null;
  provision_preview?: Preview | null;
  /** G-08-T20: the disclaimer (server copy, translated). */
  disclaimer?: Disclaimer;
}

export interface Disclaimer {
  version: string;
  title: string;
  body: string;
  rates: string;
  not_included: string;
}

export interface Profile {
  saved: boolean;
  ccpc: boolean;
  business_limit_share: string;
  business_limit_reduction: string;
  associated_group_note: string;
  first_tax_year_start: string | null;
  allocations: { province: string; percent: string }[];
  [key: string]: unknown;
}

export interface Payment {
  id: string;
  paid_on: string;
  amount: string;
  reference: string;
  source: "manual" | "tax_payments";
}

/** A refusal: 409 `{code, detail}` or 400 `{field: [message]}`. */
export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
export const corporateBase = (org: string) => `/api/v1/o/${enc(org)}/tax/corporate`;
const yearBase = (org: string, year: number) => `${corporateBase(org)}/${year}`;

export const corporateApi = {
  get: (org: string, year: number): Promise<ApiResult<Computation & Refusal>> =>
    apiRequest(yearBase(org, year)),
  compute: (
    org: string,
    year: number,
    body: { loss_to_apply?: string | null } = {},
  ): Promise<ApiResult<Computation & Refusal>> =>
    apiRequest(`${yearBase(org, year)}/compute`, { method: "POST", body }),
  confirm: (
    org: string,
    year: number,
    body: { version: number; attested: boolean },
  ): Promise<ApiResult<Computation & Refusal>> =>
    apiRequest(`${yearBase(org, year)}/confirm`, { method: "POST", body }),
  versions: (
    org: string,
    year: number,
  ): Promise<ApiResult<{ tax_year: number; versions: Version[] } & Refusal>> =>
    apiRequest(`${yearBase(org, year)}/versions`),
  diff: (
    org: string,
    year: number,
    from?: number | null,
    to?: number | null,
  ): Promise<ApiResult<Diff & Refusal>> => {
    const query = new URLSearchParams();
    if (from) query.set("from", String(from));
    if (to) query.set("to", String(to));
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return apiRequest(`${yearBase(org, year)}/diff${suffix}`);
  },
};

export const profileApi = {
  get: (org: string): Promise<ApiResult<Profile & Refusal>> =>
    apiRequest(`${corporateBase(org)}/profile`),
  save: (
    org: string,
    body: Partial<Omit<Profile, "saved">>,
  ): Promise<ApiResult<Profile & Refusal>> =>
    apiRequest(`${corporateBase(org)}/profile`, { method: "PUT", body }),
};

export const paymentsApi = {
  list: (
    org: string,
    year: number,
  ): Promise<ApiResult<{ payments: Payment[]; total: string } & Refusal>> =>
    apiRequest(`${yearBase(org, year)}/payments`),
  add: (
    org: string,
    year: number,
    body: { paid_on: string; amount: string; reference: string },
  ): Promise<ApiResult<Payment & Refusal>> =>
    apiRequest(`${yearBase(org, year)}/payments`, { method: "POST", body }),
  remove: (org: string, year: number, id: string): Promise<ApiResult<Refusal>> =>
    apiRequest(`${yearBase(org, year)}/payments/${enc(id)}`, { method: "DELETE" }),
};

export const corporateUrl = (org: string, year?: number) =>
  year ? `/o/${org}/tax/corporate/${year}` : `/o/${org}/tax/corporate`;
export const journalUrl = (org: string, id: string) => `/o/${org}/accounting/journals/${id}`;
export const reportUrl = (org: string, report: string, params: Record<string, string>) =>
  `/o/${org}/reports/${report}?${new URLSearchParams(params).toString()}`;
export const ccaUrl = (org: string, year: number) => `/o/${org}/tax/cca/${year}`;
export const ratesUrl = (org: string) => `/o/${org}/tax/corporate/rates`;

/** The first message of a refusal: the 409 detail, else the first field error. */
export function refusalMessage(body: Refusal | undefined): string | null {
  if (!body || typeof body !== "object") return null;
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}
