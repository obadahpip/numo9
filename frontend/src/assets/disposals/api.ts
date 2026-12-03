/**
 * Client for the disposals API (I-05-T09), under `/api/v1/o/<org>/assets/`. Every call resolves
 * (never throws on an HTTP error). Shapes mirror `backend/numo9/assets/disposal_api.py`; amounts
 * are strings with two decimals.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

import type { JournalRef, Refusal } from "../depreciation/api";

export type DisposalKind = "sale" | "scrap" | "trade_in" | "lost";
export const DISPOSAL_KINDS: readonly DisposalKind[] = ["sale", "scrap", "trade_in", "lost"];
export type GainLoss = "gain" | "loss" | "none";

export interface AssetRef {
  id: string;
  number: string;
  name: string;
}

/** What the drawer sends (preview and post). */
export interface DisposalInput {
  disposal_date: string;
  kind: DisposalKind;
  proceeds?: string | null;
  cost_pct?: string;
  currency?: string;
  foreign_proceeds?: string | null;
  exchange_rate?: string | null;
  invoice?: string | null;
  bank_transaction?: string | null;
  notes?: string;
}

export interface JournalLinePreview {
  account: { id: string; code: string; name: string };
  debit: string;
  credit: string;
  book: "both" | "accounting" | "tax";
  description: string;
}

export interface DisposalPreview {
  asset: AssetRef;
  disposal_date: string;
  kind: DisposalKind;
  cost_pct: string;
  is_full: boolean;
  proceeds: {
    amount: string;
    currency: string;
    foreign: string | null;
    rate: string | null;
    rate_date: string | null;
    rate_source: string;
  };
  link: { kind: "invoice" | "receive"; id: string } | null;
  accounting: {
    catch_up: { amount: string; from: string | null; to: string | null; months: number };
    cost_before: string;
    cost_removed: string;
    accum_before: string;
    accum_removed: string;
    nbv: string;
    proceeds: string;
    gain_loss: string;
    result: GainLoss;
    cost_after: string;
    accum_after: string;
    residual_after: string;
    resume_from: string | null;
  };
  tax: {
    tax_year: number;
    class_no: string;
    capital_cost: string;
    proceeds: string;
    disposition: string;
    capital_gain: string;
    has_capital_gain: boolean;
    ucc_before: string;
    ucc_after: string;
  };
  journal: {
    date: string;
    lines: JournalLinePreview[];
    totals: Record<"accounting" | "tax", { debit: string; credit: string }>;
  };
}

export interface Disposal {
  id: string;
  asset: AssetRef;
  asset_type: string;
  disposal_date: string;
  kind: DisposalKind;
  kind_label: string;
  status: "posted" | "reversed";
  status_label: string;
  cost_pct: string;
  is_full: boolean;
  proceeds: string;
  currency: string;
  foreign_proceeds: string | null;
  exchange_rate: string | null;
  link: { kind: "invoice" | "receive"; id: string; label: string } | null;
  trade_in_for: AssetRef | null;
  notes: string;
  accounting: {
    catch_up: string;
    catch_up_from: string | null;
    catch_up_months: number;
    cost_removed: string;
    accum_removed: string;
    nbv: string;
    gain_loss: string;
    result: GainLoss;
  };
  tax: {
    tax_year: number;
    class_no: string;
    capital_cost: string;
    disposition: string;
    capital_gain: string;
    has_capital_gain: boolean;
  };
  journal: JournalRef | null;
  reversal_journal: JournalRef | null;
  posted_at: string | null;
  posted_by: { name: string } | null;
  reversed_at: string | null;
  reversed_by: { name: string } | null;
  reversal_reason: string;
  can_reverse: boolean;
  reverse_blocked: string;
}

export interface OpenProceeds {
  kind: "invoice" | "receive";
  id: string;
  label: string;
  date: string;
  amount: string;
  currency: string;
  foreign: string | null;
}

const enc = encodeURIComponent;
const assets = (org: string) => `/api/v1/o/${enc(org)}/assets`;

export const disposalApi = {
  preview: (
    org: string,
    asset: string,
    input: DisposalInput,
  ): Promise<ApiResult<DisposalPreview & Refusal>> =>
    apiRequest(`${assets(org)}/${enc(asset)}/dispose/preview`, { method: "POST", body: input }),
  post: (
    org: string,
    asset: string,
    input: DisposalInput,
  ): Promise<ApiResult<Disposal & Refusal>> =>
    apiRequest(`${assets(org)}/${enc(asset)}/dispose`, { method: "POST", body: input }),
  list: (
    org: string,
    query: { asset?: string; status?: "posted" | "reversed" } = {},
  ): Promise<ApiResult<{ results: Disposal[] } & Refusal>> => {
    const search = new URLSearchParams();
    if (query.asset) search.set("asset", query.asset);
    if (query.status) search.set("status", query.status);
    const text = search.toString();
    return apiRequest(`${assets(org)}/disposals${text ? `?${text}` : ""}`);
  },
  reverse: (org: string, id: string, reason: string): Promise<ApiResult<Disposal & Refusal>> =>
    apiRequest(`${assets(org)}/disposals/${enc(id)}/reverse`, {
      method: "POST",
      body: { reason },
    }),
  proceeds: (org: string): Promise<ApiResult<{ results: OpenProceeds[] } & Refusal>> =>
    apiRequest(`${assets(org)}/disposal-proceeds`),
};

/** The input the drawer's values make (empty strings left out). */
export function inputOf(values: {
  date: string;
  kind: DisposalKind;
  proceeds: string;
  costPct: string;
  link: string;
  notes: string;
}): DisposalInput {
  const input: DisposalInput = {
    disposal_date: values.date,
    kind: values.kind,
    cost_pct: values.costPct.trim() || "100",
  };
  if (values.proceeds.trim()) input.proceeds = values.proceeds.trim();
  if (values.link.startsWith("invoice:")) input.invoice = values.link.slice(8);
  if (values.link.startsWith("receive:")) input.bank_transaction = values.link.slice(8);
  if (values.notes.trim()) input.notes = values.notes.trim();
  return input;
}
