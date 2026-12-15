/** Console › Companion apps (W-02-T23): `/api/v1/platform/companion-apps/…` (platform.apps.manage). */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface ManifestProblem {
  field: string;
  code: string;
  message: string;
}

export interface RegistryApp {
  key: string;
  name: { en: string; fr: string };
  publisher: string;
  product: string;
  status: "draft" | "available" | "planned" | "retired";
  icon: string;
  included_in_founding: boolean;
  price_monthly: string | null;
  disabled: boolean;
  disabled_reason: string;
  latest_version: string | null;
  installations: number;
}

export interface RegistryVersion {
  id: string;
  version: string;
  status: "draft" | "approved" | "retired";
  scopes: { name: string; label: string; access: "read" | "write" }[];
  events: string[];
  manifest: Record<string, unknown>;
  approved_by: { id: string; name: string } | null;
  approved_at: string | null;
  retire_deadline: string | null;
  disabled: boolean;
  created_at: string;
}

export interface RegistryDetail extends RegistryApp {
  description: { en?: string; fr?: string };
  versions: RegistryVersion[];
}

export interface RegistryInstallation {
  id: string;
  organisation: { id: string; name: string };
  status: string;
  version: string;
  billing: string;
  sandbox: boolean;
  pending_consent: boolean;
  installed_at: string | null;
  uninstalled_at: string | null;
}

export interface ErrorBody {
  code?: string;
  detail?: string;
  problems?: ManifestProblem[];
}

const API = "/api/v1/platform/companion-apps";
const one = (key: string) => `${API}/${encodeURIComponent(key)}`;
type R<T> = Promise<ApiResult<T>>;

export const listRegistry = (): R<{ apps: RegistryApp[] }> => apiRequest(API);
export const getRegistryApp = (key: string): R<RegistryDetail | ErrorBody> => apiRequest(one(key));
export const lintManifest = (manifest: unknown): R<{ problems: ManifestProblem[] } | ErrorBody> =>
  apiRequest(`${API}/lint`, { method: "POST", body: { manifest } });
export const registerManifest = (manifest: unknown): R<RegistryDetail | ErrorBody> =>
  apiRequest(API, { method: "POST", body: { manifest } });
export const approveVersion = (key: string, version: string): R<RegistryDetail | ErrorBody> =>
  apiRequest(`${one(key)}/versions/${encodeURIComponent(version)}/approve`, {
    method: "POST",
    body: {},
  });
export const setStatus = (key: string, status: string): R<RegistryDetail | ErrorBody> =>
  apiRequest(one(key), { method: "PATCH", body: { status } });
export const killApp = (key: string, on: boolean, reason = ""): R<RegistryDetail | ErrorBody> =>
  apiRequest(`${one(key)}/kill`, { method: "POST", body: { on, reason } });
export const killVersion = (
  key: string,
  version: string,
  on: boolean,
): R<RegistryDetail | ErrorBody> =>
  apiRequest(`${one(key)}/versions/${encodeURIComponent(version)}/kill`, {
    method: "POST",
    body: { on },
  });
export const listInstallations = (
  key: string,
): R<{ installations: RegistryInstallation[]; active: number }> =>
  apiRequest(`${one(key)}/installations`);

export const isDetail = (body: unknown): body is RegistryDetail =>
  !!body && typeof body === "object" && "versions" in body;
