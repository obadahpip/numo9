/**
 * Tax payments API client (G-09-T27): `/api/v1/o/<org>/tax-payments/obligations/` and
 * `/payments/` — obligations by tab, pre-flight checks, pay (idempotent), approve, cancel,
 * record (assisted route), status, bank file.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type Tab = "owing" | "scheduled" | "in_progress" | "paid";
export type ObligationKind =
  "gst_hst" | "qst" | "payroll_remittance" | "corp_instalment" | "corp_balance" | "prov_payroll";
export type ObligationStatus =
  "owing" | "partly_paid" | "paid" | "refund_expected" | "nothing_owing";
export type PaymentStatus =
  | "scheduled"
  | "awaiting_approval"
  | "initiated"
  | "submitted"
  | "confirmed"
  | "failed"
  | "cancelled"
  | "needs_review";
export type PaymentRoute = "provider" | "bank_file" | "assisted";
export type Severity = "ok" | "info" | "warning" | "error";

export interface Person {
  id: string;
  name: string;
}

export interface Named {
  id: string;
  name: string;
}

export interface PaymentSummary {
  id: string;
  status: PaymentStatus;
  status_label: string;
  amount: string;
  route: PaymentRoute;
  scheduled_for: string | null;
  initiated_by: Person | null;
  created_at: string;
}

export interface Obligation {
  id: string;
  kind: ObligationKind;
  kind_label: string;
  agency: "cra" | "rq";
  agency_label: string;
  label: string;
  registration: string | null;
  program_account: string;
  period_start: string | null;
  period_end: string | null;
  due_date: string;
  amount_due: string;
  paid_elsewhere: string;
  amount_paid: string;
  balance: string;
  status: ObligationStatus;
  status_label: string;
  return_filed: boolean;
  payable: boolean;
  in_flight: PaymentSummary | null;
  tab: Tab;
}

export interface RouteInfo {
  route: "provider" | "bank_file" | "assisted_only" | "unavailable";
  provider_key: string;
  label: string;
  sandbox?: boolean;
  message?: string;
  default_source_account?: Named | null;
}

export interface Gate {
  product: string;
  product_name: string;
  feature: string;
  hidden: number;
  packages: { code: string; name: string }[];
}

export interface ObligationList {
  results: Obligation[];
  counts: Record<Tab, number>;
  owing_total: string;
  gated: Gate[];
  route: RouteInfo;
  bank_accounts: Named[];
  kinds: { value: ObligationKind; label: string }[];
  can: { initiate: boolean; approve: boolean };
}

export interface Check {
  key: string;
  severity: Severity;
  message: string;
  help: string;
}

export interface Preflight {
  can_pay: boolean;
  checks: Check[];
}

export interface AssistedPayload {
  agency: "cra" | "rq";
  agency_label: string;
  link: string;
  business_number: string;
  program_account: string;
  period_end: string | null;
  amount: string;
  reference: string;
}

export interface Payment extends PaymentSummary {
  obligation: {
    id: string;
    label: string;
    kind: ObligationKind;
    agency: "cra" | "rq";
    program_account: string;
    due_date: string;
  };
  currency: string;
  route_label: string;
  provider_key: string;
  provider_ref: string;
  attempt_no: number;
  confirmation_no: string;
  failure_reason: string;
  source_account: Named | null;
  payment_date: string | null;
  journal: { id: string; number: number | null } | null;
  receipt: { id: string; name: string } | null;
  approved_by: Person | null;
  submitted_at: string | null;
  confirmed_at: string | null;
  next_step: (AssistedPayload & { route: "assisted" }) | null;
  posting_error: string;
  bank_file: string | null;
}

export interface TimelineEvent {
  from: PaymentStatus | null;
  from_label: string | null;
  to: PaymentStatus;
  to_label: string;
  source: string;
  source_label: string;
  actor: Person | null;
  note: string;
  at: string;
  data: Record<string, string>;
}

export interface PaymentDetail extends Payment {
  timeline: TimelineEvent[];
  can: {
    approve: boolean;
    cancel: boolean;
    send: boolean;
    retry: boolean;
    download_bank_file: boolean;
    confirm_bank: boolean;
  };
}

export interface ObligationDetail extends Obligation {
  details: Record<string, unknown>;
  payments: Payment[];
  preflight: Preflight;
  assisted: AssistedPayload;
  route: RouteInfo;
  bank_accounts: Named[];
  can: { initiate: boolean };
}

export interface PayRequest {
  obligation: string;
  amount?: string;
  source_account?: string | null;
  payment_date?: string | null;
  scheduled_for?: string | null;
  totp_code?: string;
}

export interface SendError {
  code: string;
  message: string;
}

/** 201 (created) or 200 (the payment already in progress). */
export interface PayResult {
  created: boolean;
  message?: string;
  send_error?: SendError | null;
  payment: PaymentDetail;
}

/** 400 of the pre-flight: the checks that refuse the payment. */
export interface PreflightRefusal extends Preflight {
  code: "taxpayments.preflight";
  detail: string;
}

export interface PaymentState {
  id: string;
  status: PaymentStatus;
  status_label: string;
  confirmation_no: string;
  failure_reason: string;
  final: boolean;
  receipt: boolean;
  updated_at: string;
}

export interface RecordRequest {
  paid_on: string;
  confirmation_no: string;
  source_account: string | null;
  amount?: string;
  confirm_duplicate?: boolean;
}

export type FieldErrors = Record<string, string[]>;

export interface ListFilters {
  tab?: Tab;
  kind?: string;
  registration?: string;
  status?: string;
}

export const taxPaymentsBase = (org: string) => `/api/v1/o/${encodeURIComponent(org)}/tax-payments`;

function query(params: Record<string, string | undefined>): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) if (value) search.set(key, value);
  const text = search.toString();
  return text ? `?${text}` : "";
}

export const taxPaymentsApi = {
  obligations: (org: string, filters: ListFilters = {}): Promise<ApiResult<ObligationList>> =>
    apiRequest(`${taxPaymentsBase(org)}/obligations/${query({ ...filters })}`),
  obligation: (
    org: string,
    id: string,
    review: { amount?: string; source_account?: string; payment_date?: string } = {},
  ): Promise<ApiResult<ObligationDetail>> =>
    apiRequest(`${taxPaymentsBase(org)}/obligations/${id}${query(review)}`),
  pay: (
    org: string,
    body: PayRequest,
  ): Promise<ApiResult<PayResult | PreflightRefusal | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/`, { method: "POST", body }),
  record: (
    org: string,
    obligation: string,
    body: RecordRequest,
  ): Promise<ApiResult<PaymentDetail | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/obligations/${obligation}/record`, {
      method: "POST",
      body,
    }),
  payment: (org: string, id: string): Promise<ApiResult<PaymentDetail>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}`),
  status: (org: string, id: string): Promise<ApiResult<PaymentState>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/status`),
  approve: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ send_error: SendError | null; payment: PaymentDetail } | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/approve`, { method: "POST" }),
  cancel: (org: string, id: string, reason = ""): Promise<ApiResult<PaymentDetail | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/cancel`, {
      method: "POST",
      body: { reason },
    }),
  send: (
    org: string,
    id: string,
  ): Promise<ApiResult<{ send_error: SendError | null; payment: PaymentDetail } | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/send`, { method: "POST" }),
  retry: (
    org: string,
    id: string,
  ): Promise<ApiResult<PayResult | PreflightRefusal | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/retry`, { method: "POST", body: {} }),
  bankFileUrl: (org: string, id: string) => `${taxPaymentsBase(org)}/payments/${id}/bank-file`,
  confirmBank: (
    org: string,
    id: string,
    bank_reference: string,
  ): Promise<ApiResult<PaymentDetail | FieldErrors>> =>
    apiRequest(`${taxPaymentsBase(org)}/payments/${id}/bank-confirm`, {
      method: "POST",
      body: { bank_reference },
    }),
  receiptUrl: (org: string, documentId: string) =>
    `/api/v1/o/${encodeURIComponent(org)}/files/${documentId}/url`,
};

/** The first message of a 400 body, whatever field it is on. */
export function firstError(body: unknown): string | undefined {
  if (!body || typeof body !== "object") return undefined;
  const record = body as Record<string, unknown>;
  if (typeof record.detail === "string") return record.detail;
  for (const value of Object.values(record)) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return undefined;
}

/** Payment statuses still moving (the live region polls them). */
export const MOVING: ReadonlySet<PaymentStatus> = new Set(["initiated", "submitted"]);
