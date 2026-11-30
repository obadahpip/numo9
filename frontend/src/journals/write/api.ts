/**
 * Manual journals write API client (C-03-T10): `POST journals`, `POST journals/check`,
 * `POST journals/<id>/post` under `/api/v1/o/<org>/`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { CashRemedy } from "@/banking/api";

import { journalsUrl, type Book, type Journal, type TaxCategory } from "../api";

/** The journal types a person chooses (C-03-T01); system types never reach the picker. */
export const SELECTABLE_TYPES = ["general", "adjusting", "reclass", "tax_adjustment"] as const;
export type JournalTypeKey = (typeof SELECTABLE_TYPES)[number];

export interface LineInput {
  account: string;
  debit: string;
  credit: string;
  book: Book;
  contact: string | null;
  description: string;
  /** K-07-T18: the Schedule 1 category key of a tax adjustment line. */
  tax_category?: string | null;
}

export interface JournalInput {
  date: string;
  journal_type: JournalTypeKey;
  narration: string;
  auto_reverse_on: string | null;
  lines: LineInput[];
  attachments: string[];
  override_reason?: string;
  post?: boolean;
}

export interface Problem {
  code: string;
  message: string;
}

export interface Shortfall {
  account: { id: string; label: string };
  change: string;
  at_date: string;
  date: string;
  at_today: string;
  today: string;
  lowest: string;
  lowest_on: string;
  message: string;
  /** F-07: what the organisation's negative-balance policy says for the person. */
  action?: "allow" | "warn" | "block";
  account_type?: string;
  /** F-07-T06: suggested fixes (a transfer from a funded account, a Shareholder-loan entry). */
  remedies?: CashRemedy[];
}

export interface CheckResult {
  ok: boolean;
  errors: Problem[];
  shortfalls: Shortfall[];
  adviser: boolean;
  /** F-07: may post past a warning with a reason (an adviser or allowed to approve). */
  may_override?: boolean;
  needs: { attachment: boolean; contact_lines: number[] };
}

export interface Refusal {
  code?: string;
  detail?: string;
  errors?: Problem[];
  adviser?: boolean;
  shortfalls?: Shortfall[];
}

/** K-07-T18: the lines a journal of `type` sends — a tax adjustment's are in the tax book. */
export function linesFor(type: JournalTypeKey, lines: LineInput[]): LineInput[] {
  const filled = filledLines(lines);
  if (type === "tax_adjustment") {
    return filled.map((line) => ({
      ...line,
      book: "tax",
      tax_category: line.tax_category || null,
    }));
  }
  return filled.map((line) => ({
    ...line,
    book: line.book === "tax" ? "both" : line.book,
    tax_category: null,
  }));
}

/** Revenue and expense lines of a tax adjustment need a category (server rule, K-07-T04). */
export const CATEGORY_TYPES: ReadonlySet<string> = new Set(["revenue", "expense"]);

export const writeApi = {
  /** The Schedule 1 categories a tax adjustment line picks from (K-07-T18). */
  taxCategories: (org: string): Promise<ApiResult<{ results: TaxCategory[] }>> =>
    apiRequest(`/api/v1/o/${encodeURIComponent(org)}/tax-adjustment-categories`),
  check: (org: string, body: JournalInput): Promise<ApiResult<CheckResult>> =>
    apiRequest<CheckResult>(journalsUrl(org, "/check"), { method: "POST", body }),
  create: (org: string, body: JournalInput): Promise<ApiResult<Journal & Refusal>> =>
    apiRequest<Journal & Refusal>(journalsUrl(org), { method: "POST", body }),
  /** C-04-T07 workflow actions on an existing journal. */
  action: (
    org: string,
    id: string,
    action: "post" | "submit" | "approve" | "reject" | "withdraw" | "reverse",
    body: Record<string, unknown> = {},
  ): Promise<ApiResult<Journal & Refusal>> =>
    apiRequest<Journal & Refusal>(journalsUrl(org, `/${encodeURIComponent(id)}/${action}`), {
      method: "POST",
      body,
    }),
};

/** Lines with an account and an amount: what the server is asked about. */
export function filledLines(lines: LineInput[]): LineInput[] {
  return lines.filter(
    (line) => line.account && (Number(line.debit) > 0 || Number(line.credit) > 0),
  );
}
