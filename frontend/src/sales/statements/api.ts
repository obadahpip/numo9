/**
 * Bulk statement runs API client (D-07-T09): `/api/v1/o/<org>/statement-runs…` — a draft run
 * with its preview (who gets a statement, for how much, or why not), send, and the run's results.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type StatementKind = "outstanding" | "activity";
export type RunStatus = "draft" | "running" | "done" | "failed";

export interface RunRow {
  contact: string;
  name: string;
  currency: string;
  amount_due?: string;
  aging?: Record<string, string>;
  recipients?: string[];
  status: "ready" | "skipped" | "sent" | "failed";
  reason?: string;
  send?: string;
}

export interface StatementRun {
  id: string;
  kind: StatementKind;
  as_at: string;
  period_start: string | null;
  contacts: string[];
  include_zero: boolean;
  status: RunStatus;
  status_label: string;
  sent_count: number;
  skipped_count: number;
  failed_count: number;
  job: string | null;
  run_at: string | null;
  created_at: string;
  preview?: RunRow[];
  ready_count?: number;
  results?: RunRow[];
}

export interface RunInput {
  kind: StatementKind;
  as_at: string;
  from?: string;
  contacts: string[];
  include_zero: boolean;
}

export interface Refusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

type Result<T> = Promise<ApiResult<T>>;
const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/statement-runs`;

export const statementRunsApi = {
  create: (org: string, body: RunInput): Result<StatementRun & Refusal> =>
    apiRequest(base(org), { method: "POST", body }),
  get: (org: string, id: string): Result<StatementRun> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}`),
  send: (org: string, id: string): Result<StatementRun & Refusal> =>
    apiRequest(`${base(org)}/${encodeURIComponent(id)}/send`, { method: "POST", body: {} }),
};
