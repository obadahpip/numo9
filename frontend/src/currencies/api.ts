/** Currencies and exchange-rates API client (R-01-T08): `/api/v1/o/<org>/currencies…`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RateSource = "identity" | "manual" | "import" | "feed";

/** The rate a document of a date uses (`exchange-rates/resolve`). */
export interface ResolvedRate {
  rate: string;
  from: string;
  to: string;
  date: string;
  rate_date: string;
  source: RateSource;
  provider: string;
  is_fallback: boolean;
  /** "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026)" */
  label: string;
}

export interface CurrencyOption {
  code: string;
  name: string;
  decimals: number;
}

export interface OrgCurrency extends CurrencyOption {
  is_enabled: boolean;
  latest_rate: ResolvedRate | null;
}

export interface CurrenciesPayload {
  base_currency: string;
  base_locked: boolean;
  first_posting_date: string | null;
  /** R-02-T09: documents print every amount with its currency code ("CAD 1,000.00"). */
  show_currency_code?: boolean;
  results: OrgCurrency[];
  available?: CurrencyOption[];
}

export interface ExchangeRateRow {
  id: string;
  date: string;
  from: string;
  to: string;
  rate: string;
  source: "manual" | "import";
  reason: string;
  created_at: string;
}

export interface HistoryDay {
  date: string;
  feed_rate: string | null;
  override: ExchangeRateRow | null;
  /** The rate documents of that day use (the override, else the feed). */
  rate: string | null;
}

export interface HistoryPayload {
  currency: string;
  to: string;
  date_from: string;
  date_to: string;
  results: HistoryDay[];
}

/** A 400 answer: `code` plus field messages. */
export type FieldErrors = { code?: string } & Record<string, string[] | string | undefined>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}`;

const query = (params: Record<string, string | undefined>) => {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
};

export const getCurrencies = (org: string, all = false): Promise<ApiResult<CurrenciesPayload>> =>
  apiRequest<CurrenciesPayload>(`${base(org)}/currencies${all ? "?all=1" : ""}`);

export const enableCurrency = (
  org: string,
  code: string,
): Promise<ApiResult<OrgCurrency | FieldErrors>> =>
  apiRequest<OrgCurrency | FieldErrors>(`${base(org)}/currencies`, {
    method: "POST",
    body: { code },
  });

export const setCurrencyEnabled = (
  org: string,
  code: string,
  isEnabled: boolean,
): Promise<ApiResult<OrgCurrency | FieldErrors>> =>
  apiRequest<OrgCurrency | FieldErrors>(`${base(org)}/currencies/${encodeURIComponent(code)}`, {
    method: "PATCH",
    body: { is_enabled: isEnabled },
  });

/** R-02-T09: the document option "always show the currency code". */
export const setShowCurrencyCode = (
  org: string,
  show: boolean,
): Promise<ApiResult<Omit<CurrenciesPayload, "results"> | FieldErrors>> =>
  apiRequest<Omit<CurrenciesPayload, "results"> | FieldErrors>(`${base(org)}/currencies`, {
    method: "PATCH",
    body: { show_currency_code: show },
  });

export const changeBaseCurrency = (
  org: string,
  code: string,
): Promise<ApiResult<Omit<CurrenciesPayload, "results"> | FieldErrors>> =>
  apiRequest<Omit<CurrenciesPayload, "results"> | FieldErrors>(`${base(org)}/currencies/base`, {
    method: "POST",
    body: { code },
  });

export const getHistory = (
  org: string,
  params: { currency: string; to?: string; date_from?: string; date_to?: string },
): Promise<ApiResult<HistoryPayload>> =>
  apiRequest<HistoryPayload>(`${base(org)}/exchange-rates${query(params)}`);

export const setOverride = (
  org: string,
  body: { currency: string; to?: string; date: string; rate: string; reason: string },
): Promise<ApiResult<ExchangeRateRow | FieldErrors>> =>
  apiRequest<ExchangeRateRow | FieldErrors>(`${base(org)}/exchange-rates`, {
    method: "POST",
    body,
  });

export const removeOverride = (
  org: string,
  id: string,
  reason: string,
): Promise<ApiResult<null | FieldErrors>> =>
  apiRequest<null | FieldErrors>(`${base(org)}/exchange-rates/${encodeURIComponent(id)}`, {
    method: "DELETE",
    body: { reason },
  });

export const resolveRate = (
  org: string,
  params: { currency: string; date: string; to?: string },
): Promise<ApiResult<ResolvedRate | FieldErrors>> =>
  apiRequest<ResolvedRate | FieldErrors>(`${base(org)}/exchange-rates/resolve${query(params)}`);

/** Rates accept "1.3684", "1,3684" (fr-CA) — normalised to a decimal string, or null. */
export function parseRate(text: string): string | null {
  const cleaned = text.trim().replace(/\s/g, "").replace(",", ".");
  if (!/^\d+(\.\d+)?$/.test(cleaned)) return null;
  return Number(cleaned) > 0 ? cleaned : null;
}

/** The first message of a 400 answer's field (or of any field). */
export function firstError(errors: FieldErrors, field?: string): string | null {
  const pick = (value: unknown) =>
    Array.isArray(value) && typeof value[0] === "string" ? value[0] : null;
  if (field) return pick(errors[field]);
  for (const [key, value] of Object.entries(errors)) {
    if (key !== "code" && pick(value)) return pick(value);
  }
  return null;
}

// ---- unrealised exchange revaluation (R-02-T07 / T10) -----------------------------------------

export interface RevaluationRow {
  kind: "receivable" | "payable" | "bank";
  account: { id: string; code: string; name: string };
  contact: { id: string; name: string } | null;
  currency: string;
  foreign_balance: string;
  carried: string;
  rate: string;
  revalued: string;
  adjustment: string;
}

export interface RevaluationPreview {
  date: string;
  reverse_on: string;
  rows: RevaluationRow[];
  total: string;
  /** A revaluation already posted for the date (its id), or null. */
  posted: string | null;
}

export interface Revaluation {
  id: string;
  date: string;
  reverse_on: string;
  total: string;
  status: "posted" | "reversed";
  reversed_on: string | null;
  journal: { id: string; number: string | null; url: string };
  rows: RevaluationRow[];
}

export const previewRevaluation = (
  org: string,
  date: string,
): Promise<ApiResult<RevaluationPreview | FieldErrors>> =>
  apiRequest<RevaluationPreview | FieldErrors>(
    `${base(org)}/fx-revaluations/preview${query({ date })}`,
  );

export const postRevaluation = (
  org: string,
  date: string,
): Promise<ApiResult<Revaluation | FieldErrors>> =>
  apiRequest<Revaluation | FieldErrors>(`${base(org)}/fx-revaluations`, {
    method: "POST",
    body: { date },
  });

export const listRevaluations = (org: string): Promise<ApiResult<{ results: Revaluation[] }>> =>
  apiRequest<{ results: Revaluation[] }>(`${base(org)}/fx-revaluations`);
