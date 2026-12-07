/**
 * Console → Operations (S-04-T12 monitoring): `/api/v1/platform/ops/…`, platform.ops.view.
 * Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type TileKey =
  "availability" | "error_rate" | "api_p95" | "report_p95" | "dashboard_p95" | "queue_lag";

export interface StatusTile {
  key: TileKey;
  /** null when Prometheus has no value (or can't be reached). */
  value: number | null;
  target: number;
  unit: "ratio" | "seconds";
  better: "higher" | "lower";
  state: "ok" | "breach" | "unknown";
}

export interface Incident {
  id: string;
  alertname: string;
  severity: string;
  service: string;
  status: "firing" | "resolved";
  summary: string;
  metric: string;
  threshold: string;
  duration: string;
  runbook: string;
  runbook_url: string;
  started_at: string;
  ended_at: string | null;
  notifications: number;
}

export interface Monitoring {
  generated_at: string;
  prometheus: { configured: boolean; reachable: boolean };
  tiles: StatusTile[];
  alerts: Incident[];
  incidents: Incident[];
  top_errors: { view: string; count: number }[];
  latency: { t: string; value: number | null }[];
}

export const getMonitoring = (): Promise<ApiResult<Monitoring>> =>
  apiRequest<Monitoring>("/api/v1/platform/ops/monitoring");
