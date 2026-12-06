/**
 * Pay-runs list (N-02-T19): `GET /api/v1/o/<org>/payroll/runs` with filters and counts by status,
 * and its saved views (list views API, D-09-T03, list `payroll.runs`).
 */
import { apiRequest, type ApiResult } from "@/auth/client";
import type { ListView, ListViewInput } from "@/sales/invoices/savedViews";

import type { RunStatus, RunType } from "./runApi";

export const RUN_STATUSES: readonly RunStatus[] = [
  "draft",
  "calculated",
  "submitted",
  "approved",
  "posted",
  "paid",
  "voided",
];
export const RUN_TYPES: readonly RunType[] = [
  "regular",
  "bonus",
  "termination",
  "correction",
  "reversal",
];
export const PAY_RUN_LIST_KEY = "payroll.runs";

export interface PayRunRow {
  id: string;
  number: string;
  run_type: RunType;
  run_type_label: string;
  status: RunStatus;
  status_label: string;
  stale: boolean;
  schedule: { id: string; name: string } | null;
  period_start: string;
  period_end: string;
  pay_date: string;
  employees: number | null;
  gross: string;
  net: string;
  approval_amount: string;
  created_at: string;
}

export interface PayRunPage {
  count: number;
  status_counts: Record<RunStatus, number>;
  results: PayRunRow[];
}

export interface PayRunFilters {
  statuses: RunStatus[];
  runType: RunType | null;
  schedule: string | null;
  q: string;
}

export const EMPTY_FILTERS: PayRunFilters = { statuses: [], runType: null, schedule: null, q: "" };

export function listQuery(filters: PayRunFilters, limit = 100, offset = 0): string {
  const params = new URLSearchParams();
  if (filters.statuses.length) params.set("status", filters.statuses.join(","));
  if (filters.runType) params.set("run_type", filters.runType);
  if (filters.schedule) params.set("schedule", filters.schedule);
  if (filters.q.trim()) params.set("q", filters.q.trim());
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  return params.toString();
}

const views = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/views`;

export const payRunListApi = {
  list: (org: string, filters: PayRunFilters): Promise<ApiResult<PayRunPage>> =>
    apiRequest(`/api/v1/o/${encodeURIComponent(org)}/payroll/runs?${listQuery(filters)}`),
  views: (org: string): Promise<ApiResult<ListView[]>> =>
    apiRequest(`${views(org)}?list=${encodeURIComponent(PAY_RUN_LIST_KEY)}`),
  createView: (org: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(views(org), { method: "POST", body: { list: PAY_RUN_LIST_KEY, ...body } }),
  updateView: (org: string, id: string, body: ListViewInput): Promise<ApiResult<ListView>> =>
    apiRequest(`${views(org)}/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  removeView: (org: string, id: string): Promise<ApiResult<unknown>> =>
    apiRequest(`${views(org)}/${encodeURIComponent(id)}`, { method: "DELETE" }),
};

/** The saved view's fields for the current filters. */
export function viewFields(filters: PayRunFilters): ListViewInput {
  const saved: Record<string, string> = {};
  if (filters.statuses.length) saved.status = filters.statuses.join(",");
  if (filters.runType) saved.run_type = filters.runType;
  if (filters.schedule) saved.schedule = filters.schedule;
  if (filters.q.trim()) saved.q = filters.q.trim();
  return { filters: saved, columns: [], sort: ["-pay_date"], density: "comfortable" };
}

/** The filters a saved view holds (unknown values dropped). */
export function filtersOf(view: ListView): PayRunFilters {
  const text = (value: string | string[] | undefined) =>
    Array.isArray(value) ? (value[0] ?? "") : (value ?? "");
  const type = text(view.filters.run_type);
  return {
    statuses: text(view.filters.status)
      .split(",")
      .filter((s): s is RunStatus => (RUN_STATUSES as readonly string[]).includes(s)),
    runType: (RUN_TYPES as readonly string[]).includes(type) ? (type as RunType) : null,
    schedule: text(view.filters.schedule) || null,
    q: text(view.filters.q),
  };
}
