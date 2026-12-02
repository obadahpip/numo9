/**
 * Client for the CCA claim API (I-03-T19), under `/api/v1/o/<org>/tax/cca/<tax_year>`. Every call
 * resolves (never throws on an HTTP error). Shapes mirror `backend/numo9/assets/cca_api.py`;
 * amounts are strings with two decimals (negative with a leading minus).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type ClaimStatus = "draft" | "posted" | "reopened";
export type LossEffect = "creates" | "increases" | "none";

export interface JournalRef {
  id: string;
  number: string;
  date: string;
}

export interface CcaRow {
  class_no: string;
  description: string;
  rate: string | null;
  method: "db" | "sl" | null;
  half_year_rule: boolean | null;
  opening_source: "rolled" | "entered";
  opening_ucc: string;
  additions: string;
  dispositions: string;
  adjustments: string;
  ucc_before_cca: string;
  max_cca: string;
  claim: string;
  closing_ucc: string;
  recapture: string;
  terminal_loss: string;
  unclaimed: string;
}

export interface CcaImpact {
  net_income: string;
  book_amortization: string;
  ni_before_cca: string;
  max_cca: string;
  claim: string;
  ni_after_cca: string;
  loss_before: string;
  loss_after: string;
  loss_created: string;
  loss_increased: string;
  carry_forward: string;
  unclaimed: string;
  ucc_carried_forward: string;
  loss_effect: LossEffect;
}

export interface CcaSchedule {
  tax_year: number;
  year: { start: string; end: string; days: number; is_short: boolean; fraction: string };
  status: ClaimStatus;
  status_label: string;
  editable: boolean;
  version: number;
  claim_max_even_if_loss: boolean;
  journal: JournalRef | null;
  reversal_journal: JournalRef | null;
  posted_at: string | null;
  posted_by: { name: string } | null;
  reopened_at: string | null;
  reopened_by: { name: string } | null;
  reopen_reason: string;
  changed_at: string | null;
  changed_by: { name: string } | null;
  feed_version: number;
  rows: CcaRow[];
  totals: Record<string, string>;
  impact: CcaImpact;
  optimal: Record<string, string>;
  carry_forward: { amount_created: string; applied: string; remaining: string } | null;
}

/** A refusal: 409 `{code, detail}` or 400 `{field: …}` (`claims: {class_no: [message]}`). */
export interface Refusal {
  code?: string;
  detail?: string;
  claims?: Record<string, string[]>;
  [field: string]: unknown;
}

const enc = encodeURIComponent;
const base = (org: string, year: number) => `/api/v1/o/${enc(org)}/tax/cca/${year}`;

export const ccaApi = {
  get: (org: string, year: number): Promise<ApiResult<CcaSchedule & Refusal>> =>
    apiRequest(base(org, year)),
  save: (
    org: string,
    year: number,
    body: { version: number; claims: Record<string, string>; claim_max_even_if_loss?: boolean },
  ): Promise<ApiResult<CcaSchedule & Refusal>> =>
    apiRequest(base(org, year), { method: "PATCH", body }),
  post: (org: string, year: number): Promise<ApiResult<CcaSchedule & Refusal>> =>
    apiRequest(`${base(org, year)}/post`, { method: "POST", body: {} }),
  reopen: (org: string, year: number, reason: string): Promise<ApiResult<CcaSchedule & Refusal>> =>
    apiRequest(`${base(org, year)}/reopen`, { method: "POST", body: { reason } }),
};

export const ccaUrl = (org: string, year?: number) =>
  year ? `/o/${org}/tax/cca/${year}` : `/o/${org}/tax/cca`;
export const journalUrl = (org: string, id: string) => `/o/${org}/accounting/journals/${id}`;

/** The first message of a refusal: the 409 detail, else the first field error. */
export function refusalMessage(body: Refusal | undefined): string | null {
  if (!body || typeof body !== "object") return null;
  if (typeof body.detail === "string") return body.detail;
  for (const value of Object.values(body)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return null;
}
