/**
 * Client for the T5 worksheet (N-08-T11), under `/api/v1/o/<org>/payroll/year-end/`: flagged
 * accounts, recipients (SIN / BN write-only — answers carry the masked identifier), the worksheet
 * of a tax year, refresh from the ledger and manual payments. Every call resolves.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type T5Kind = "eligible_dividend" | "other_dividend" | "interest";
export const T5_KINDS: T5Kind[] = ["eligible_dividend", "other_dividend", "interest"];
export const RECIPIENT_TYPES = ["1", "2", "3", "4", "5"] as const;
export type RecipientType = (typeof RECIPIENT_TYPES)[number];

export interface RecipientRef {
  id: string;
  name: string;
  recipient_type: RecipientType;
  recipient_type_label: string;
  identifier: string;
  has_identifier: boolean;
}

export interface WorksheetPayment {
  id: string;
  date: string;
  kind: T5Kind;
  kind_label: string;
  amount: string;
  source: "ledger" | "manual";
  journal: { id: string; number: number | null } | null;
  description: string;
  recipient: RecipientRef | null;
}

export interface FlaggedAccount {
  id: string;
  kind: T5Kind;
  kind_label: string;
  account: { id: string; code: string; name: string };
}

export interface WorksheetProblem {
  level: "fix" | "check";
  code: string;
  message: string;
  payment?: string;
  recipient?: string;
}

export interface Worksheet {
  tax_year: number;
  payments: WorksheetPayment[];
  totals: Partial<Record<T5Kind, string>>;
  recipients: { recipient: RecipientRef; totals: Partial<Record<T5Kind, string>> }[];
  problems: WorksheetProblem[];
  accounts: FlaggedAccount[];
  refreshed?: { added: number; removed: number; matched: number };
}

export interface RecipientInput {
  recipient_type: RecipientType;
  last_name?: string;
  first_name?: string;
  second_holder?: string;
  business_name?: string;
  sin?: string;
  bn?: string;
  city?: string;
  province?: string;
}

export interface PaymentInput {
  date: string;
  kind: T5Kind;
  amount: string;
  recipient: string | null;
  description?: string;
}

export interface AccountOption {
  id: string;
  code: string;
  name: string;
}

export interface Refusal {
  code?: string;
  detail?: string;
  errors?: Record<string, string[]>;
}

const base = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/payroll/year-end`;

export const t5Api = {
  worksheet: (org: string, year: number): Promise<ApiResult<Worksheet>> =>
    apiRequest<Worksheet>(`${base(org)}/${year}/t5/worksheet`),
  refresh: (org: string, year: number): Promise<ApiResult<Worksheet>> =>
    apiRequest<Worksheet>(`${base(org)}/${year}/t5/worksheet/refresh`, { method: "POST" }),
  recipients: (org: string): Promise<ApiResult<{ results: RecipientRef[] }>> =>
    apiRequest<{ results: RecipientRef[] }>(`${base(org)}/t5/recipients`),
  addRecipient: (org: string, body: RecipientInput): Promise<ApiResult<RecipientRef>> =>
    apiRequest<RecipientRef>(`${base(org)}/t5/recipients`, { method: "POST", body }),
  addPayment: (org: string, year: number, body: PaymentInput): Promise<ApiResult<{ id: string }>> =>
    apiRequest<{ id: string }>(`${base(org)}/${year}/t5/payments`, { method: "POST", body }),
  setRecipient: (
    org: string,
    year: number,
    payment: string,
    recipient: string | null,
  ): Promise<ApiResult<{ id: string }>> =>
    apiRequest<{ id: string }>(`${base(org)}/${year}/t5/payments/${payment}`, {
      method: "PATCH",
      body: { recipient },
    }),
  deletePayment: (org: string, year: number, payment: string): Promise<ApiResult<null>> =>
    apiRequest<null>(`${base(org)}/${year}/t5/payments/${payment}`, { method: "DELETE" }),
  flagAccount: (org: string, account: string, kind: T5Kind): Promise<ApiResult<{ id: string }>> =>
    apiRequest<{ id: string }>(`${base(org)}/t5/accounts`, {
      method: "POST",
      body: { account, kind },
    }),
  unflagAccount: (org: string, flag: string): Promise<ApiResult<null>> =>
    apiRequest<null>(`${base(org)}/t5/accounts/${flag}`, { method: "DELETE" }),
  accounts: (org: string): Promise<ApiResult<{ results: AccountOption[] }>> =>
    apiRequest<{ results: AccountOption[] }>(
      `/api/v1/o/${encodeURIComponent(org)}/accounts?status=active`,
    ),
};
