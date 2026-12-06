/** Client for Settings › Developers (W-01-T27/T28): `/api/v1/o/<org>/developers/…`. */
import { apiRequest, type ApiResult, type Numo9Error } from "@/auth/client";

export interface ScopeOption {
  name: string;
  label: string;
  description: string;
  access: "read" | "write" | "manage";
}

export interface ScopeGroup {
  product: string;
  product_name: string;
  in_package: boolean;
  scopes: ScopeOption[];
}

export interface Person {
  id: string;
  name: string;
}

export interface ApiKey {
  id: string;
  name: string;
  prefix: string;
  scopes: string[];
  mode: "live" | "test";
  active: boolean;
  created_at: string;
  created_by: Person | null;
  last_used_at: string | null;
  expires_at: string | null;
  revoked_at: string | null;
  /** Only in the create response: the plain key, shown once. */
  key?: string;
}

export interface OAuthApp {
  id: string;
  name: string;
  grant: "authorization_code" | "client_credentials";
  client_id: string | null;
  scopes: string[];
  redirect_uris: string[];
  active: boolean;
  created_at: string;
  disabled_at: string | null;
  /** Only in the create response of a client-credentials app. */
  client_secret?: string | null;
}

export interface WebhookEventType {
  type: string;
  label: string;
  description: string;
}

export interface WebhookEndpoint {
  id: string;
  url: string;
  description: string;
  events: string[];
  status: "active" | "disabled";
  failure_count: number;
  failing_since: string | null;
  last_success_at: string | null;
  disabled_at: string | null;
  disabled_reason: string;
  rotating_until: string | null;
  created_at: string;
  secret?: string;
  resent?: number;
}

export interface Delivery {
  id: string;
  event_id: string;
  event_type: string;
  attempt: number;
  status: "pending" | "succeeded" | "failed" | "abandoned";
  manual: boolean;
  scheduled_at: string;
  attempted_at: string | null;
  status_code: number | null;
  latency_ms: number | null;
  error: string;
  request_body?: string | null;
  response_excerpt?: string;
}

export interface RequestLogRow {
  id: string;
  created_at: string;
  credential_kind: "api_key" | "oauth";
  credential_id: string;
  credential_name: string;
  method: string;
  path: string;
  status_code: number;
  latency_ms: number;
  request_id: string;
}

export const developersBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/developers`;

type R<T> = Promise<ApiResult<T>>;
const get = <T>(org: string, path: string): R<T> => apiRequest<T>(`${developersBase(org)}${path}`);
const post = <T>(org: string, path: string, body?: unknown): R<T | Numo9Error> =>
  apiRequest<T | Numo9Error>(`${developersBase(org)}${path}`, { method: "POST", body: body ?? {} });

export const listScopes = (org: string) => get<{ results: ScopeGroup[] }>(org, "/scopes");
export const listKeys = (org: string) => get<{ results: ApiKey[] }>(org, "/keys");
export const createKey = (org: string, name: string, scopes: string[]) =>
  post<ApiKey>(org, "/keys", { name, scopes });
export const revokeKey = (org: string, id: string, confirm: string) =>
  post<ApiKey>(org, `/keys/${encodeURIComponent(id)}/revoke`, { confirm });

export const listApps = (org: string) => get<{ results: OAuthApp[] }>(org, "/oauth-apps");
export const createApp = (
  org: string,
  body: { name: string; grant: OAuthApp["grant"]; scopes: string[]; redirect_uris: string[] },
) => post<OAuthApp>(org, "/oauth-apps", body);
export const disableApp = (org: string, id: string, confirm: string) =>
  post<OAuthApp>(org, `/oauth-apps/${encodeURIComponent(id)}/disable`, { confirm });

export const listEventTypes = (org: string) =>
  get<{ results: WebhookEventType[] }>(org, "/webhook-events");
export const listEndpoints = (org: string) => get<{ results: WebhookEndpoint[] }>(org, "/webhooks");
export const createEndpoint = (org: string, url: string, events: string[], description: string) =>
  post<WebhookEndpoint>(org, "/webhooks", { url, events, description });
const hook = (id: string) => `/webhooks/${encodeURIComponent(id)}`;
export const revealSecret = (org: string, id: string) =>
  get<{ secret: string }>(org, `${hook(id)}/secret`);
export const rotateSecret = (org: string, id: string) =>
  post<WebhookEndpoint>(org, `${hook(id)}/rotate`);
export const sendTestEvent = (org: string, id: string) => post<Delivery>(org, `${hook(id)}/test`);
export const enableEndpoint = (org: string, id: string) =>
  post<WebhookEndpoint>(org, `${hook(id)}/enable`);
export const disableEndpoint = (org: string, id: string) =>
  post<WebhookEndpoint>(org, `${hook(id)}/disable`);
export const removeEndpoint = (org: string, id: string) =>
  apiRequest<unknown>(`${developersBase(org)}${hook(id)}`, { method: "DELETE" });
export const listDeliveries = (org: string, id: string) =>
  get<{ results: Delivery[] }>(org, `${hook(id)}/deliveries`);
export const getDelivery = (org: string, id: string, delivery: string) =>
  get<Delivery>(org, `${hook(id)}/deliveries/${encodeURIComponent(delivery)}`);
export const redeliver = (org: string, id: string, delivery: string) =>
  post<Delivery>(org, `${hook(id)}/deliveries/${encodeURIComponent(delivery)}/redeliver`);

export const listRequests = (org: string, status = "") =>
  get<{ results: RequestLogRow[]; has_more: boolean; next_before: string | null }>(
    org,
    `/request-log${status ? `?status=${encodeURIComponent(status)}` : ""}`,
  );

/** First human message of a DRF 400 body (`{"field": ["message"]}`), for inline errors. */
export function firstError(body: unknown): string | null {
  if (!body || typeof body !== "object") return null;
  for (const value of Object.values(body as Record<string, unknown>)) {
    if (typeof value === "string") return value;
    if (Array.isArray(value) && value.length) {
      const item = value[0] as unknown;
      if (typeof item === "string") return item;
      if (item && typeof item === "object" && "message" in item) return String(item.message);
    }
  }
  return null;
}
