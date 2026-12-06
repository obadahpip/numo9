/** Tax-payment route settings API client (P-06-T15): `/api/v1/o/<org>/tax-payments/route`. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type Route = "provider" | "bank_file" | "assisted_only";
export type BankFileFormat = "cpa005" | "csv";

export interface Choice<T extends string = string> {
  value: T;
  label: string;
}

export interface ProviderChoice {
  key: string;
  label: string;
  sandbox: boolean;
}

export interface Named {
  id: string;
  name: string;
  last4?: string;
}

export interface RouteSettings {
  route: Route;
  provider_key: string;
  source_account: Named | null;
  bank_file_format: BankFileFormat;
  bank_file_originator: Named | null;
  saved: boolean;
  /** The assisted route (pay on the CRA / Revenu Québec site, then record it) is always offered. */
  assisted_always: boolean;
  routes: Choice<Route>[];
  providers: ProviderChoice[];
  formats: Choice<BankFileFormat>[];
  bank_accounts: Named[];
  originators: Named[];
  can: { manage: boolean };
}

export interface RouteChange {
  route: Route;
  provider_key?: string;
  source_account?: string | null;
  bank_file_format?: BankFileFormat;
  bank_file_originator?: string | null;
}

export interface ConnectionTest {
  route: Route;
  provider_key: string;
  ok: boolean;
  configured: boolean;
  message: string;
  latency_ms: number | null;
}

/** 400: field → messages. */
export type RouteErrors = Record<string, string[]>;

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/tax-payments/route`;

export const taxPaymentRouteApi = {
  get: (org: string): Promise<ApiResult<RouteSettings>> => apiRequest(base(org)),
  save: (org: string, body: RouteChange): Promise<ApiResult<RouteSettings | RouteErrors>> =>
    apiRequest(base(org), { method: "PUT", body }),
  test: (
    org: string,
    body: { route?: Route; provider_key?: string } = {},
  ): Promise<ApiResult<ConnectionTest>> =>
    apiRequest(`${base(org)}/test`, { method: "POST", body }),
};

/** The first message of a 400 body, whatever field it is on. */
export function firstError(body: unknown): string | undefined {
  if (!body || typeof body !== "object") return undefined;
  for (const value of Object.values(body as Record<string, unknown>)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return undefined;
}
