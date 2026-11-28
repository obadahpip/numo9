/**
 * Optional reconciliation API client (F-05-T11): `/api/v1/o/<org>/bank-accounts/<id>/reconcile/…`
 * — settings, the statement lines to reconcile (left pane, progress counts), suggestions, find,
 * match, split, create from line, unreconcile and the reconciliation report (+ its export).
 *
 * Refusals are `{code, detail, ...params}`: 409 `banking.reconcile.disabled` on writes when the
 * account has reconciliation off, 422 `banking.reconcile.difference` with `difference`, 422
 * `banking.reconcile.bill_payment_unavailable` when a bill is matched before bill payments exist,
 * 403 `banking.reconcile.locked` when unreconciling in a locked Bank period.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { TaxPortion } from "../api";

export interface ReconcileSettings {
  enabled: boolean;
  opening_balance: string;
  opening_date: string | null;
  date_window: number;
}

export type ReconcileSettingsChanges = Partial<ReconcileSettings>;

export interface ReconcileLine {
  id: string;
  date: string;
  amount: string;
  description: string;
  payee: string;
  reference: string;
  status: "uncoded" | "coded" | "matched" | "ignored";
  reconciled: boolean;
  /** The active match's id (lines endpoint only). */
  match?: string | null;
}

export interface LineCounts {
  reconciled: number;
  unreconciled: number;
  total: number;
}

export type LineState = "unreconciled" | "reconciled" | "all";

export interface LedgerCandidate {
  ref: string;
  /** The journal's number (an integer sequence for ledger journals). */
  journal: { id: string; number: string | number };
  line: number;
  date: string;
  amount: string;
  kind: string;
  source: { type: string; id: string | null };
  contact: string;
  description: string;
}

export interface Suggestion {
  kind: "ledger" | "invoice";
  score: number;
  reasons: Record<string, number>;
  amount: string;
  date: string;
  days_apart: number;
  ledger_line?: LedgerCandidate;
  invoice?: {
    id: string;
    number: string;
    contact: string;
    due_date: string | null;
    open_balance: string;
  };
}

interface OpenDocument {
  id: string;
  number: string;
  contact: { id: string; name: string };
  date: string;
  due_date: string | null;
  total: string;
}

export interface OpenInvoice extends OpenDocument {
  open_balance: string;
}

export interface OpenBill extends OpenDocument {
  supplier_invoice_no: string;
  amount_due: string;
  /** False while no bill payment service exists: matching a bill is refused (422). */
  payable: boolean;
}

export interface FindResults {
  invoices: OpenInvoice[];
  bills: OpenBill[];
  ledger_lines: LedgerCandidate[];
}

export type FindKind = "invoice" | "bill" | "ledger";

export interface FindQuery {
  q?: string;
  amount?: string;
  from?: string;
  to?: string;
  kinds?: FindKind[];
  limit?: number;
}

export interface Match {
  id: string;
  kind: string;
  source: string;
  total: string;
  date: string;
  matched_by: { id: string; name: string } | null;
  matched_at: string;
  reversed_at: string | null;
  reason: string;
  statement_lines: ReconcileLine[];
  ledger_lines: {
    ref: string;
    journal: { id: string; number: string | number };
    line: number;
    amount: string;
  }[];
}

export interface Targets {
  ledger_lines?: string[];
  invoices?: { invoice: string; amount: string }[];
  bills?: { bill: string; amount: string }[];
}

export interface Remainder {
  account: string;
  description?: string;
  tax_code?: string;
  contact?: string | null;
  taxes?: TaxPortion[];
}

export interface CreateInput {
  statement_line: string;
  rule?: string | null;
  transfer_account?: string | null;
  coding?: {
    lines: { account: string; amount: string; description?: string; tax_code?: string }[];
    contact?: string | null;
    reference?: string;
    tax_mode?: "exclusive" | "inclusive" | "no_tax";
  } | null;
}

export interface ReconcileRefusal {
  code?: string;
  detail?: string;
  difference?: string;
  [field: string]: unknown;
}

export interface ReportItems<Row> {
  count: number;
  total: string;
  results: Row[];
}

export interface ReconciliationReport {
  bank_account: { id: string; name: string };
  as_of: string;
  enabled: boolean;
  opening_balance: string;
  opening_date: string | null;
  statement_balance: string;
  statement_balance_source: "statement" | "lines";
  reconciled_balance: string;
  difference: string;
  ledger_balance: string;
  progress: { reconciled: number; total: number };
  unreconciled_lines: ReportItems<ReconcileLine>;
  unpresented: ReportItems<LedgerCandidate>;
}

export type ExportFile = "pdf" | "xlsx";

const base = (org: string, account: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/bank-accounts/${encodeURIComponent(account)}/reconcile`;

function query(params: Record<string, string | number | undefined | null>): string {
  const text = new URLSearchParams(
    Object.entries(params)
      .filter((entry) => entry[1] !== undefined && entry[1] !== null && entry[1] !== "")
      .map(([key, value]) => [key, String(value)]),
  ).toString();
  return text ? `?${text}` : "";
}

export const reconcileApi = {
  settings: (
    org: string,
    account: string,
  ): Promise<ApiResult<ReconcileSettings & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/settings`),
  updateSettings: (
    org: string,
    account: string,
    body: ReconcileSettingsChanges,
  ): Promise<ApiResult<ReconcileSettings & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/settings`, { method: "PATCH", body }),
  lines: (
    org: string,
    account: string,
    filters: {
      state?: LineState;
      from?: string;
      to?: string;
      q?: string;
      limit?: number;
      offset?: number;
    } = {},
  ): Promise<ApiResult<{ results: ReconcileLine[]; counts: LineCounts }>> =>
    apiRequest(`${base(org, account)}/lines${query(filters)}`),
  suggestions: (
    org: string,
    account: string,
    line: string,
    options: { window?: number; limit?: number } = {},
  ): Promise<ApiResult<{ line: ReconcileLine; suggestions: Suggestion[] } & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/suggestions${query({ line, ...options })}`),
  find: (
    org: string,
    account: string,
    filters: FindQuery = {},
  ): Promise<ApiResult<FindResults & ReconcileRefusal>> =>
    apiRequest(
      `${base(org, account)}/find${query({
        q: filters.q,
        amount: filters.amount,
        from: filters.from,
        to: filters.to,
        kinds: filters.kinds?.join(","),
        limit: filters.limit,
      })}`,
    ),
  match: (
    org: string,
    account: string,
    body: Targets & { statement_lines: string[] },
  ): Promise<ApiResult<Match & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/match`, { method: "POST", body }),
  split: (
    org: string,
    account: string,
    body: Targets & { statement_line: string; remainder: Remainder },
  ): Promise<
    ApiResult<
      { match: Match; transaction: { id: string; kind: string; total: string } } & ReconcileRefusal
    >
  > => apiRequest(`${base(org, account)}/split`, { method: "POST", body }),
  createFromLine: (
    org: string,
    account: string,
    body: CreateInput,
  ): Promise<ApiResult<{ match: Match } & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/create-from-line`, { method: "POST", body }),
  unreconcile: (
    org: string,
    account: string,
    body: { match?: string; statement_line?: string; reason: string },
  ): Promise<ApiResult<Match & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/unreconcile`, { method: "POST", body }),
  report: (
    org: string,
    account: string,
    asOf?: string,
  ): Promise<ApiResult<ReconciliationReport & ReconcileRefusal>> =>
    apiRequest(`${base(org, account)}/report${query({ as_of: asOf })}`),
};

/** The export of the report as a file: the same body as the screen (F-05-T14). */
export function reportExportUrl(org: string, account: string, file: ExportFile, asOf?: string) {
  return `${base(org, account)}/report/export${query({ file, as_of: asOf })}`;
}

// ---- money in cents (no floating point in the totals) ---------------------------------------

/** "1,234.50" / "-86.92" / "" → cents; null when it isn't an amount with at most 2 decimals. */
export function toCents(value: string): number | null {
  const text = value.replace(/[\s,$]/g, "");
  if (!/^-?\d+(\.\d{0,2})?$/.test(text)) return null;
  const negative = text.startsWith("-");
  const [whole, fraction = ""] = text.replace("-", "").split(".");
  const cents = Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
  return negative ? -cents : cents;
}

/** Cents → "1234.50" (the API's decimal form). */
export function fromCents(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(cents);
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}
