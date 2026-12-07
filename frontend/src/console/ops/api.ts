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

/** Operations › Backups & restores (S-05-T09). */
export type BackupKind = "full" | "diff" | "documents" | "verify" | "archive" | "drill";

export interface BackupRun {
  kind: BackupKind;
  succeeded: boolean;
  started_at: string;
  finished_at: string;
  duration_seconds: number;
  size_bytes: number;
  detail: string;
}

export interface Backups {
  generated_at: string;
  status: "green" | "amber" | "red";
  reasons: string[];
  last_backup: BackupRun | null;
  last_full: BackupRun | null;
  last_documents: BackupRun | null;
  last_verify: BackupRun | null;
  last_drill: BackupRun | null;
  pitr_window: { start: string | null; end: string | null; continuous: boolean };
  next_runs: { kind: BackupKind; at: string }[];
  retention: { tier: "daily" | "weekly_full" | "monthly" | "yearly"; keep: string }[];
  recent_runs: BackupRun[];
}

export const getBackups = (): Promise<ApiResult<Backups>> =>
  apiRequest<Backups>("/api/v1/platform/ops/backups");
