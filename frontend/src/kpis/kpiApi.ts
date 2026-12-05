/**
 * Client for the management KPI APIs (H-13), under `/api/v1/o/<org>/analytics/kpis`. Every call
 * resolves (never throws on an HTTP error): screens branch on `status`.
 *
 * - `cost-accounts` (H-13-T07): the fixed / variable cost-account mapping and its choices.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type CostKind = "fixed" | "variable";

export interface CostAccountRef {
  id: string;
  code: string;
  name: string;
  subtype: string;
  /** How many sub-accounts the account has (they count with it). */
  sub_accounts: number;
}

export interface CostRow {
  id: string;
  type: "account" | "group";
  account: CostAccountRef | null;
  subtype: string;
  label: string;
}

export interface CostMapping {
  fixed: CostRow[];
  variable: CostRow[];
  choices: {
    accounts: CostAccountRef[];
    groups: { subtype: string; label: string }[];
  };
  last_change: { at: string; by: string } | null;
}

/** One entry of a `PUT`: an account (public id) or an account group (expense sub-type). */
export type CostEntry = { account: string } | { subtype: string };

export interface CostRefusal {
  code?: string;
  /** `fixed.0`, `variable.2`… → the reason in words. */
  errors?: Record<string, string>;
  detail?: string;
}

export const kpisBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/analytics/kpis`;

export const kpiApi = {
  costAccounts: (org: string): Promise<ApiResult<CostMapping>> =>
    apiRequest<CostMapping>(`${kpisBase(org)}/cost-accounts`),
  saveCostAccounts: (
    org: string,
    body: Record<CostKind, CostEntry[]>,
  ): Promise<ApiResult<CostMapping>> =>
    apiRequest<CostMapping>(`${kpisBase(org)}/cost-accounts`, { method: "PUT", body }),
};
