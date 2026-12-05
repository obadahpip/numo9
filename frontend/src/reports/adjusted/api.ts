/**
 * Adjusted trial balance API (K-10-T06): `GET /api/v1/o/<org>/reports/adjusted-tb` — the trial
 * balance with the draft proposed adjustments (AJE-1, AJE-2 …) and the adjusted balance per
 * account — and `reports/proposed-adjustments` (list, draft, replace, discard, post selected
 * through the journal approval workflow).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import { queryString } from "../api";

export type TbBook = "accounting" | "tax";
export type AdjustmentBook = "both" | "accounting" | "tax";
export type AdjustmentType = "adjusting" | "reclass" | "tax_adjustment";
export type AdjustmentState = "draft" | "awaiting_approval" | "posted" | "discarded";

export const ADJUSTED_TB_SLUG = "adjusted-trial-balance";
export const ADJUSTMENT_TYPES: readonly AdjustmentType[] = [
  "adjusting",
  "reclass",
  "tax_adjustment",
];
export const ADJUSTMENT_BOOKS: readonly AdjustmentBook[] = ["both", "accounting", "tax"];

export interface AdjustmentRef {
  id: string;
  number: number;
  label: string;
}

export interface AdjustedRow {
  key: string;
  account: { id: string; code: string; name: string; type: string };
  opening: string;
  debit: string;
  credit: string;
  closing: string;
  adjustment_debit: string;
  adjustment_credit: string;
  adjusted: string;
  /** The ten columns: opening, movement, closing, adjustment, adjusted — debit / credit each. */
  values: string[];
  adjustments: AdjustmentRef[];
}

export interface AdjustedTrialBalance {
  book: TbBook;
  date_from: string;
  date_to: string;
  rows: AdjustedRow[];
  totals: string[];
  balanced: boolean;
  difference: string;
  adjustments: AdjustmentRef[];
  /** K-10-T08: the report slug whose `/export` is this run as PDF / XLSX / CSV. */
  export_report: string;
  /** K-10-T08: whether an L-03 working-paper target is registered. */
  working_paper: { available: boolean };
}

export interface Problem {
  code: string;
  message: string;
}

export interface AdjustmentLine {
  line_no: number;
  account: { id: string; code: string; name: string; type: string };
  debit: string;
  credit: string;
  description: string;
  tax_category: string | null;
}

export interface Adjustment {
  id: string;
  number: number;
  label: string;
  date: string;
  description: string;
  book: AdjustmentBook;
  journal_type: AdjustmentType;
  status: "draft" | "posted" | "discarded";
  state: AdjustmentState;
  journal: { id: string; number: string | null; status: string } | null;
  lines: AdjustmentLine[];
  total_debit: string;
  total_credit: string;
  problems: Problem[];
  created_at: string | null;
  posted_at: string | null;
}

export interface AdjustmentLineInput {
  account: string;
  debit: string;
  credit: string;
  description: string;
  tax_category: string | null;
}

export interface AdjustmentInput {
  date: string;
  description: string;
  book: AdjustmentBook;
  journal_type: AdjustmentType;
  lines: AdjustmentLineInput[];
}

export interface PostResult {
  adjustment: Adjustment;
  outcome: "posted" | "submitted" | "refused";
  problems: Problem[];
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/reports`;
const adjustments = (org: string, rest = "") => `${base(org)}/proposed-adjustments${rest}`;

export const adjustedApi = {
  run: (
    org: string,
    params: { date_from?: string; date_to?: string; book?: TbBook },
  ): Promise<ApiResult<AdjustedTrialBalance & Refusal>> =>
    apiRequest(`${base(org)}/adjusted-tb${queryString(params)}`),
  list: (org: string): Promise<ApiResult<{ results: Adjustment[] }>> =>
    apiRequest(adjustments(org)),
  create: (org: string, body: AdjustmentInput): Promise<ApiResult<Adjustment & Refusal>> =>
    apiRequest(adjustments(org), { method: "POST", body }),
  update: (
    org: string,
    id: string,
    body: AdjustmentInput,
  ): Promise<ApiResult<Adjustment & Refusal>> =>
    apiRequest(adjustments(org, `/${encodeURIComponent(id)}`), { method: "PUT", body }),
  discard: (org: string, id: string): Promise<ApiResult<Adjustment & Refusal>> =>
    apiRequest(adjustments(org, `/${encodeURIComponent(id)}`), { method: "DELETE" }),
  post: (org: string, ids: string[]): Promise<ApiResult<{ results: PostResult[] } & Refusal>> =>
    apiRequest(adjustments(org, "/post"), { method: "POST", body: { adjustments: ids } }),
};

/** A tax-only adjustment is a Tax adjustment, and a Tax adjustment is tax-only (K-07). */
export function typeForBook(book: AdjustmentBook, current: AdjustmentType): AdjustmentType {
  if (book === "tax") return "tax_adjustment";
  return current === "tax_adjustment" ? "adjusting" : current;
}

export function bookForType(type: AdjustmentType, current: AdjustmentBook): AdjustmentBook {
  if (type === "tax_adjustment") return "tax";
  return current === "tax" ? "both" : current;
}

function cents(value: string): number {
  const n = Number(value || 0);
  return Number.isFinite(n) ? Math.round(n * 100) : 0;
}

/** Σ debits and Σ credits of the lines, in cents. */
export function lineTotals(lines: Pick<AdjustmentLineInput, "debit" | "credit">[]): {
  debit: number;
  credit: number;
} {
  return lines.reduce(
    (sum, line) => ({
      debit: sum.debit + cents(line.debit),
      credit: sum.credit + cents(line.credit),
    }),
    { debit: 0, credit: 0 },
  );
}

/** The lines worth sending: an account and an amount. */
export function filled(lines: AdjustmentLineInput[]): AdjustmentLineInput[] {
  return lines
    .filter((line) => line.account && (cents(line.debit) || cents(line.credit)))
    .map((line) => ({
      ...line,
      debit: line.debit || "0",
      credit: line.credit || "0",
      tax_category: line.tax_category || null,
    }));
}

/** The draft adjustments that may be posted: balanced, no problems, not waiting for approval. */
export function postable(item: Adjustment): boolean {
  return item.state === "draft" && item.problems.length === 0;
}
