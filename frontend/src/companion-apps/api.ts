/** Client for Settings › Numo9 apps (W-02-T16): `/api/v1/o/<org>/apps/…`. */
import { apiRequest, type ApiResult, type Numo9Error } from "@/auth/client";

export type TileState = "installed" | "included" | "addon" | "coming_soon" | "unavailable";

export interface AppScope {
  name: string;
  label: string;
  description: string;
  access: "read" | "write";
}

export interface Person {
  id: string;
  name: string;
}

export interface AppTile {
  key: string;
  name: string;
  summary: string;
  icon: string;
  publisher: string;
  state: TileState;
  price_monthly: string | null;
  currency: string;
  installable: boolean;
  reason: string;
  reason_text: string;
  version: string | null;
  installation: {
    id: string;
    status: "installed" | "suspended" | "uninstalled";
    billing: "included" | "addon";
    pending_consent: boolean;
  } | null;
}

export interface Installation {
  id: string;
  app: string;
  status: "installed" | "suspended" | "uninstalled";
  version: string;
  granted_scopes: AppScope[];
  billing: "included" | "addon";
  sandbox: boolean;
  consent_by: Person | null;
  consent_at: string | null;
  installed_at: string | null;
  suspended_at: string | null;
  suspended_reason: string;
  uninstalled_at: string | null;
  uninstalled_by: Person | null;
  pending_upgrade: {
    version: string;
    scopes: AppScope[];
    added_scopes: AppScope[];
    deadline: string | null;
  } | null;
}

export interface AppDetail extends AppTile {
  description: string;
  scopes: AppScope[];
  events: string[];
  billing_summary: string;
  stops_on_uninstall: string[];
  stays_on_uninstall: string[];
  current: Installation | null;
  history: Installation[];
}

export interface ActivityCall {
  at: string;
  method: string;
  path: string;
  status_code: number;
  latency_ms: number;
}

export interface ActivityDelivery {
  at: string;
  event_type: string;
  attempt: number;
  status: "pending" | "succeeded" | "failed" | "abandoned";
  status_code: number | null;
  error: string;
}

export interface Health {
  state: "healthy" | "failing" | "idle" | "suspended";
  last_call_at: string | null;
  last_success_at: string | null;
  failure_count: number;
  failing_since: string | null;
  message: string;
}

export interface Activity {
  installation: Installation;
  health: Health;
  calls: ActivityCall[];
  deliveries: ActivityDelivery[];
}

export const appsBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/apps`;

type R<T> = Promise<ApiResult<T>>;
const post = <T>(org: string, path: string, body?: unknown): R<T | Numo9Error> =>
  apiRequest<T | Numo9Error>(`${appsBase(org)}${path}`, { method: "POST", body: body ?? {} });
const app = (key: string) => `/${encodeURIComponent(key)}`;

export const listApps = (org: string) => apiRequest<{ apps: AppTile[] }>(appsBase(org));
export const getApp = (org: string, key: string) =>
  apiRequest<AppDetail | Numo9Error>(`${appsBase(org)}${app(key)}`);
export const installApp = (org: string, key: string, consent: string[]) =>
  post<AppDetail>(org, `${app(key)}/install`, { consent });
export const uninstallApp = (org: string, key: string) =>
  post<AppDetail>(org, `${app(key)}/uninstall`);
export const acceptUpgrade = (org: string, key: string, consent: string[]) =>
  post<AppDetail>(org, `${app(key)}/accept-upgrade`, { consent });
export const suspendApp = (org: string, key: string, reason = "") =>
  post<AppDetail>(org, `${app(key)}/suspend`, { reason });
export const resumeApp = (org: string, key: string) => post<AppDetail>(org, `${app(key)}/resume`);
export const getActivity = (org: string, installation: string) =>
  apiRequest<Activity | Numo9Error>(
    `${appsBase(org)}/installations/${encodeURIComponent(installation)}/activity`,
  );

export const isError = (body: unknown): body is Numo9Error =>
  !!body && typeof body === "object" && "code" in body && !("key" in body);
