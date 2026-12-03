/**
 * Client for the credit-terms accounts (FN-04-T11): `GET` / `PATCH
 * /api/v1/o/<org>/finance/credit-terms/accounts`. Every call resolves (never throws on an HTTP
 * error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type CreditTermsRole =
  "discount_received" | "discount_allowed" | "interest_income" | "interest_expense" | "penalty";

export interface AccountRef {
  id: string;
  code: string;
  name: string;
}

export interface RoleMapping {
  role: CreditTermsRole;
  label: string;
  /** The mapped account, or null: the default posts. */
  account: AccountRef | null;
  /** The chart's account the postings use when nothing is mapped. */
  default: AccountRef | null;
  /** The accounts this role accepts (type, active, postable). */
  choices: AccountRef[];
}

export interface CreditTermsAccounts {
  accounts: RoleMapping[];
  last_change: { at: string; by: string } | null;
}

export interface MappingRefusal {
  code?: string;
  errors?: Partial<Record<CreditTermsRole, string[]>>;
  detail?: string;
}

const url = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/finance/credit-terms/accounts`;

export const creditTermsApi = {
  accounts: (org: string): Promise<ApiResult<CreditTermsAccounts>> =>
    apiRequest<CreditTermsAccounts>(url(org)),
  save: (
    org: string,
    changes: Partial<Record<CreditTermsRole, string | null>>,
  ): Promise<ApiResult<CreditTermsAccounts>> =>
    apiRequest<CreditTermsAccounts>(url(org), { method: "PATCH", body: changes }),
};
