/**
 * Aging API client (K-03-T06, T07): `/api/v1/o/<org>/reports/aging/…` — the organisation's aging
 * settings (buckets, basis) and the bulk "send statements" for the contacts chosen on the aged
 * receivables report (queued as one statement run).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface AgingSettings {
  buckets: number[];
  basis: "due_date" | "invoice_date";
  columns: { key: string; label: string }[];
}

export interface Refusal {
  code?: string;
  detail?: string;
}

export interface QueuedStatements {
  run: string;
  job: string | null;
  contacts: number;
  status: "queued";
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/reports/aging`;

/** "30, 60, 90" → [30, 60, 90]; anything not a whole number → null. */
export function parseBuckets(text: string): number[] | null {
  const parts = text
    .split(/[,;\s]+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (!parts.length || parts.some((p) => !/^\d+$/.test(p))) return null;
  return parts.map(Number);
}

export const agingApi = {
  settings: (org: string): Promise<ApiResult<AgingSettings & Refusal>> =>
    apiRequest(`${base(org)}/settings`),
  saveSettings: (
    org: string,
    body: { buckets: number[] | string; basis: string },
  ): Promise<ApiResult<AgingSettings & Refusal>> =>
    apiRequest(`${base(org)}/settings`, { method: "PUT", body }),
  sendStatements: (
    org: string,
    body: { contacts: string[]; as_of?: string },
  ): Promise<ApiResult<QueuedStatements & Refusal>> =>
    apiRequest(`${base(org)}/statements`, { method: "POST", body }),
};
