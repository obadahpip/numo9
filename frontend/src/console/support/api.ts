/**
 * Console → Support (T-05H-T09): `/api/v1/platform/support/…` (platform.support.view / manage).
 * Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type SlaState = "on_track" | "at_risk" | "breached" | "met";
export type Severity = "sev-1" | "sev-2" | "sev-3" | "sev-4";

export interface SlaClock {
  due: string;
  state: SlaState;
  remaining_hours: number | null;
  business_hours: boolean;
}

export interface QueueRow {
  id: string;
  number: number;
  source: "in_app" | "github";
  kind: string;
  severity: Severity;
  module: string;
  title: string;
  status: string;
  organisation: { id: string; name: string } | null;
  github_number: number | null;
  github_url: string;
  sync_state: string;
  has_screenshot: boolean;
  reported_at: string;
  acknowledged_at: string | null;
  resolved_at: string | null;
  sla: {
    state: SlaState;
    acknowledge_by: string;
    workaround_by: string | null;
    resolve_by: string | null;
    clocks: Record<string, SlaClock>;
    holidays_checked: boolean;
  };
}

export interface Stats {
  due: number;
  on_time: number;
  compliance: number | null;
  median_business_hours: number | null;
}

export interface Dashboard {
  since: string;
  generated_at: string;
  received: number;
  open: number;
  open_by_severity: Record<Severity, number>;
  breached: number;
  at_risk: number;
  acknowledge: Stats;
  resolve: Stats;
  by_module: { module: string; count: number }[];
}

export interface QueueFilters {
  severity?: string;
  state?: string;
  open?: boolean;
  q?: string;
}

const BASE = "/api/v1/platform/support";

export function getQueue(filters: QueueFilters): Promise<ApiResult<{ requests: QueueRow[] }>> {
  const params = new URLSearchParams();
  if (filters.severity) params.set("severity", filters.severity);
  if (filters.state) params.set("state", filters.state);
  if (filters.open) params.set("open", "1");
  if (filters.q) params.set("q", filters.q);
  const query = params.toString();
  return apiRequest(`${BASE}/requests${query ? `?${query}` : ""}`);
}

export const getDashboard = (days = 30): Promise<ApiResult<Dashboard>> =>
  apiRequest(`${BASE}/dashboard?days=${days}`);

export const acknowledge = (id: string): Promise<ApiResult<QueueRow>> =>
  apiRequest(`${BASE}/requests/${id}/acknowledge`, { method: "POST" });

export const screenshotUrl = (id: string): string => `${BASE}/requests/${id}/screenshot`;

/** The latest nightly integrity run (T-05H-T13). */
export interface IntegrityResult {
  org: string;
  org_name: string;
  check: string;
  status: "ok" | "failed" | "skipped" | "error";
  difference: string;
  details: Record<string, unknown>[];
}

export interface Integrity {
  run: number | null;
  started_at: string | null;
  finished_at: string | null;
  organisations: number;
  failures: number;
  summary: Record<string, Record<string, number>>;
  failing: IntegrityResult[];
}

export const getIntegrity = (): Promise<ApiResult<Integrity>> => apiRequest(`${BASE}/integrity`);
