/**
 * Client for the CRA tables in use (N-12-T13): `GET /api/v1/o/<org>/payroll/editions?date=` — the
 * edition per jurisdiction (federal + the 13 provinces and territories) on a date and the editions
 * in force over time. Every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface EditionInForce {
  id: string;
  name: string;
  tax_year: number;
  effective_from: string;
  /** First day the next edition applies (exclusive); null while it is the latest. */
  effective_until: string | null;
  status: "active" | "superseded";
  status_label: string;
}

export interface TablesInUse {
  date: string;
  in_use: { jurisdiction: string; jurisdiction_label: string; edition: EditionInForce | null }[];
  editions: (EditionInForce & { in_use: boolean })[];
}

export function editionsUrl(org: string, date: string): string {
  const query = date ? `?date=${encodeURIComponent(date)}` : "";
  return `/api/v1/o/${encodeURIComponent(org)}/payroll/editions${query}`;
}

export const tablesInUseApi = {
  get: (org: string, date: string): Promise<ApiResult<TablesInUse>> =>
    apiRequest<TablesInUse>(editionsUrl(org, date)),
};
