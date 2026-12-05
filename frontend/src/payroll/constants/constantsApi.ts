/**
 * Client for the payroll constants in use (N-01-T06): `GET
 * /api/v1/o/<org>/payroll/constants?date=&province=`. Decimals arrive as plain text
 * ("0.0595", "74600"); every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export interface BracketRow {
  lower: string;
  upper: string | null;
  rate: string;
  constant: string;
}

export interface PayrollConstants {
  pay_date: string;
  edition: { id: string; name: string; tax_year: number; effective_from: string };
  jurisdiction: string;
  quebec: boolean;
  federal: {
    brackets: BracketRow[];
    bpaf_max: string;
    bpaf_min: string;
    canada_employment_amount: string;
    quebec_abatement: string;
  };
  provincial: { brackets: BracketRow[]; bpa: string; constants: Record<string, string> };
  pension: {
    plan: "CPP" | "QPP";
    rate: string;
    ympe: string;
    basic_exemption: string;
    max_contribution: string;
    second_rate: string;
    yampe: string;
    second_max_contribution: string;
  };
  ei: { rate: string; mie: string; max_premium: string; employer_multiplier: string };
  qpip: {
    employee_rate: string;
    employer_rate: string;
    max_insurable: string;
    max_employee: string;
    max_employer: string;
  } | null;
}

/** A 400 answer: the field's message and a stable code (`payroll.edition.none`, …). */
export interface ConstantsRefusal {
  code?: string;
  detail?: string;
  [field: string]: unknown;
}

export const PROVINCES = [
  "AB",
  "BC",
  "MB",
  "NB",
  "NL",
  "NS",
  "NT",
  "NU",
  "ON",
  "PE",
  "QC",
  "SK",
  "YT",
] as const;

export function constantsUrl(org: string, date: string, province: string): string {
  const query = new URLSearchParams();
  if (date) query.set("date", date);
  if (province) query.set("province", province);
  const suffix = query.toString();
  return `/api/v1/o/${encodeURIComponent(org)}/payroll/constants${suffix ? `?${suffix}` : ""}`;
}

export const payrollConstantsApi = {
  get: (org: string, date: string, province: string): Promise<ApiResult<PayrollConstants>> =>
    apiRequest<PayrollConstants>(constantsUrl(org, date, province)),
};

/** The message of a refusal: the first field's first message, else `detail`. */
export function refusalMessage(body: unknown): string {
  const refusal = (body ?? {}) as ConstantsRefusal;
  for (const [key, value] of Object.entries(refusal)) {
    if (key !== "code" && Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return typeof refusal.detail === "string" ? refusal.detail : "";
}
