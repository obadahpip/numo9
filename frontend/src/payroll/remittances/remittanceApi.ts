/**
 * Client for the remittance endpoints (N-07-T12): `GET /api/v1/o/<org>/payroll/remittances/`,
 * `GET …/<id>`, `POST …/<id>/payments`, `GET|POST …/profiles`. Money arrives as plain text
 * ("1541.90"); every call resolves (never throws on an HTTP error).
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RemittanceStatus = "open" | "due" | "overdue" | "paid";
export type RemitterType = "regular" | "quarterly" | "accelerated_1" | "accelerated_2";

/** "Pay from Numo9" comes with tax payments (G-09): shown, disabled and explained. */
export interface PayState {
  available: boolean;
  available_after: string;
  reason: string;
  help: string;
}

export interface Profile {
  id: string;
  registration: { id: string; number: string };
  remitter_type: RemitterType;
  remitter_type_label: string;
  effective_from: string;
  effective_to: string | null;
  amwa: string | null;
  amwa_year: number | null;
  note: string;
}

export interface RemittanceRow {
  id: string;
  period_start: string;
  period_end: string;
  nominal_due_date: string;
  due_date: string;
  rolled: boolean;
  holidays_checked: boolean;
  remitter_type: RemitterType;
  status: RemittanceStatus;
  status_label: string;
  amount: string;
  paid_amount: string;
  balance: string;
  recalculated_after_payment: boolean;
  run_count: number;
}

export interface CalendarPeriod {
  remitter_type: RemitterType;
  start: string;
  end: string;
  nominal_due: string;
  due_date: string;
  rolled: boolean;
  holidays_checked: boolean;
  remittance: string | null;
  status: RemittanceStatus | null;
  amount: string | null;
}

export interface RemittanceList {
  today: string;
  profile: Profile | null;
  remittances: RemittanceRow[];
  calendar: CalendarPeriod[];
  pay: PayState;
  can: { record_payment: boolean; manage: boolean };
  empty_message: string;
}

export interface Component {
  /** CRA rows, or the Revenu Québec rows of an `rq` remittance (N-07-T06). */
  key: "cpp" | "cpp2" | "ei" | "income_tax" | "qpp" | "qpp2" | "qpip" | "quebec_tax" | "hsf";
  label: string;
  /** null: an employer-only component (the Health Services Fund). */
  employee: string | null;
  employer: string | null;
  total: string;
}

export interface RunShare {
  id: string;
  number: string;
  run_type: string;
  status: string;
  pay_date: string;
  off_cycle: boolean;
  reversal: boolean;
  amount: string;
}

export interface Payment {
  id: string;
  method: "g09" | "manual";
  method_label: string;
  confirmation: string;
  amount: string;
  paid_on: string;
  bank_account: string;
  journal: { id: string; number: number; href: string };
  recorded_by: string | null;
}

export interface RemittanceDetail {
  id: string;
  agency: string;
  rp_account: string;
  remitter_type: RemitterType;
  remitter_type_label: string;
  period_start: string;
  period_end: string;
  nominal_due_date: string;
  due_date: string;
  rolled: boolean;
  holidays_checked: boolean;
  status: RemittanceStatus;
  status_label: string;
  gross_payroll: string;
  employee_count: number;
  run_count: number;
  components: Component[];
  amount: string;
  paid_amount: string;
  balance: string;
  rq_amount: string;
  rq_note: string;
  recalculated_after_payment: boolean;
  runs: RunShare[];
  payments: Payment[];
  bank_accounts: { id: string; name: string; code: string }[];
  pay: PayState;
  can: { record_payment: boolean; manage: boolean };
  /** Record-payment answers only. */
  created?: boolean;
  payment?: Payment;
}

export interface ProfilesBody {
  current: Profile | null;
  profiles: Profile[];
  rp_accounts: { id: string; number: string }[];
  remitter_types: { value: RemitterType; label: string }[];
}

export interface PaymentInput {
  reference: string;
  paid_on: string;
  bank_account: string;
  amount?: string | null;
  idempotency_key: string;
  override_reason?: string;
}

export interface ProfileInput {
  remitter_type: RemitterType;
  effective_from: string;
  registration?: string | null;
}

export function remittancesUrl(org: string, rest = ""): string {
  return `/api/v1/o/${encodeURIComponent(org)}/payroll/remittances/${rest}`;
}

export const remittanceApi = {
  list: (org: string): Promise<ApiResult<RemittanceList>> =>
    apiRequest<RemittanceList>(remittancesUrl(org)),
  get: (org: string, id: string): Promise<ApiResult<RemittanceDetail>> =>
    apiRequest<RemittanceDetail>(remittancesUrl(org, encodeURIComponent(id))),
  recordPayment: (
    org: string,
    id: string,
    input: PaymentInput,
  ): Promise<ApiResult<RemittanceDetail | Record<string, unknown>>> =>
    apiRequest<RemittanceDetail | Record<string, unknown>>(
      remittancesUrl(org, `${encodeURIComponent(id)}/payments`),
      { method: "POST", body: input },
    ),
  profiles: (org: string): Promise<ApiResult<ProfilesBody>> =>
    apiRequest<ProfilesBody>(remittancesUrl(org, "profiles")),
  changeProfile: (
    org: string,
    input: ProfileInput,
  ): Promise<ApiResult<ProfilesBody | Record<string, unknown>>> =>
    apiRequest<ProfilesBody | Record<string, unknown>>(remittancesUrl(org, "profiles"), {
      method: "POST",
      body: input,
    }),
};

/** The person-readable message of a refusal: `detail`, else the first field message. */
export function refusalMessage(body: unknown): string {
  const refusal = (body ?? {}) as Record<string, unknown>;
  if (typeof refusal.detail === "string" && refusal.detail) return refusal.detail;
  for (const [key, value] of Object.entries(refusal)) {
    if (key === "code" || !Array.isArray(value)) continue;
    const first: unknown = value[0];
    if (typeof first === "string") return first;
    if (first && typeof first === "object" && "message" in first) {
      return String((first as { message: unknown }).message);
    }
  }
  return "";
}

/** The ledger asks for a reason before a payment takes the bank below zero (F-07). */
export function needsOverrideReason(body: unknown): boolean {
  return JSON.stringify(body ?? {}).includes("override_reason");
}
