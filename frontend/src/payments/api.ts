/** Online-payments API client (P-01): `/api/v1/o/<org>/payments/…` — Stripe Connect. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type CardState = "not_connected" | "onboarding" | "active" | "restricted" | "unreachable";
export type GatewayStatus = "onboarding" | "active" | "restricted" | "rejected" | "disconnected";
export type MethodKey = "card" | "wallets" | "acss_debit";
export type StepKey = "connect" | "verify" | "methods";

export interface Banner {
  level: "info" | "warning" | "error";
  title: string;
  items: string[];
  deadline: string | null;
  action: "finish_setup" | "refresh" | "support";
}

export interface HealthCard {
  state: CardState;
  status?: GatewayStatus;
  account?: string;
  mode?: "test" | "live";
  charges_enabled?: boolean;
  payouts_enabled?: boolean;
  figures: {
    currency: string;
    volume_30_days: { count: number; amount: string };
    pending_payout: string;
    failed_30_days: number;
    last_webhook_at: string | null;
    status_refreshed_at: string | null;
    last_checked_at: string | null;
    as_of: string;
  } | null;
  banner: Banner | null;
  unreachable: { since: string; reason: string; incident_id: string; message: string } | null;
}

export interface AccountRef {
  id: string;
  code: string;
  name: string;
}

export interface MethodRow {
  method: MethodKey;
  label: string;
  enabled: boolean;
  available: boolean;
  reason: string;
}

export interface GatewayState {
  connected: boolean;
  steps: { current: StepKey; done: StepKey[] };
  card: HealthCard;
  publishable_key: string;
  can: { manage: boolean };
  client_secret?: string;
  gateway: {
    status: GatewayStatus;
    status_label: string;
    topology: "express" | "standard";
    mode: "test" | "live";
    account: string;
    charges_enabled: boolean;
    payouts_enabled: boolean;
    details_submitted: boolean;
    status_refreshed_at: string | null;
    banner: Banner | null;
    methods: MethodRow[];
    mapping: {
      clearing_account: AccountRef | null;
      fee_account: AccountRef | null;
      payout_account: AccountRef | null;
      explanation: string;
    };
    choices: {
      clearing_accounts: AccountRef[];
      fee_accounts: AccountRef[];
      payout_accounts: AccountRef[];
    };
  } | null;
}

export interface Mapping {
  clearing_account?: string;
  fee_account?: string;
  payout_account?: string;
}

export const paymentsUrl = (org: string, suffix: string) =>
  `/api/v1/o/${encodeURIComponent(org)}/payments/${suffix}`;

export const getGateway = (org: string): Promise<ApiResult<GatewayState>> =>
  apiRequest<GatewayState>(paymentsUrl(org, "gateway"));

export const getHealth = (org: string): Promise<ApiResult<HealthCard>> =>
  apiRequest<HealthCard>(paymentsUrl(org, "health"));

export const connectStripe = (org: string): Promise<ApiResult<GatewayState>> =>
  apiRequest<GatewayState>(paymentsUrl(org, "gateway/connect"), { method: "POST" });

export const onboardingLink = (org: string): Promise<ApiResult<{ url: string }>> =>
  apiRequest<{ url: string }>(paymentsUrl(org, "gateway/onboarding-link"), {
    method: "POST",
    body: {},
  });

export const refreshGateway = (org: string): Promise<ApiResult<GatewayState>> =>
  apiRequest<GatewayState>(paymentsUrl(org, "gateway/refresh"), { method: "POST" });

export const dashboardLink = (org: string): Promise<ApiResult<{ url: string }>> =>
  apiRequest<{ url: string }>(paymentsUrl(org, "gateway/dashboard"), { method: "POST" });

export const saveMethods = (org: string, methods: MethodKey[]): Promise<ApiResult<GatewayState>> =>
  apiRequest<GatewayState>(paymentsUrl(org, "gateway/methods"), {
    method: "PATCH",
    body: { methods },
  });

export const saveMapping = (org: string, mapping: Mapping): Promise<ApiResult<GatewayState>> =>
  apiRequest<GatewayState>(paymentsUrl(org, "gateway/mapping"), {
    method: "PATCH",
    body: mapping,
  });

export interface Pending {
  count: number;
  amount: string;
  parts: { label: string; count: number; amount: string }[];
}

export const getPending = (org: string): Promise<ApiResult<Pending>> =>
  apiRequest<Pending>(paymentsUrl(org, "gateway/disconnect"));

export const disconnectStripe = (
  org: string,
): Promise<ApiResult<GatewayState & { detail?: string; code?: string; pending?: Pending }>> =>
  apiRequest(paymentsUrl(org, "gateway/disconnect"), {
    method: "POST",
    body: { confirm: "DISCONNECT" },
  });

/** A practice's own Stripe account (P-01-T17): `/api/v1/practice/payments/…?practice=<id>`. */
export interface PracticeGatewayState {
  practice: { id: string; name: string };
  connected: boolean;
  steps: { current: StepKey; done: StepKey[] };
  card: HealthCard;
  publishable_key: string;
  client_secret?: string;
  gateway: {
    status: GatewayStatus;
    status_label: string;
    mode: "test" | "live";
    account: string;
    charges_enabled: boolean;
    payouts_enabled: boolean;
    banner: Banner | null;
  } | null;
}

const practiceUrl = (practice: string, suffix: string) =>
  `/api/v1/practice/payments/${suffix}?practice=${encodeURIComponent(practice)}`;

export const getPracticeGateway = (practice: string): Promise<ApiResult<PracticeGatewayState>> =>
  apiRequest<PracticeGatewayState>(practiceUrl(practice, "gateway"));

export const connectPracticeStripe = (practice: string): Promise<ApiResult<PracticeGatewayState>> =>
  apiRequest<PracticeGatewayState>(practiceUrl(practice, "gateway/connect"), { method: "POST" });

export const practiceOnboardingLink = (practice: string): Promise<ApiResult<{ url: string }>> =>
  apiRequest<{ url: string }>(practiceUrl(practice, "gateway/onboarding-link"), {
    method: "POST",
  });

export const refreshPracticeGateway = (
  practice: string,
): Promise<ApiResult<PracticeGatewayState>> =>
  apiRequest<PracticeGatewayState>(practiceUrl(practice, "gateway/refresh"), { method: "POST" });

/** Online payments and pay links of an invoice (P-02-T15). */
export interface InvoiceOnline {
  available: boolean;
  /** P-04-T10: the invoice's automatic collection, if any. */
  collection?: {
    status: "scheduled" | "processing" | "succeeded" | "stopped";
    attempts: number;
    next_attempt_on: string | null;
    last_error: string;
    stop_reason: string;
  } | null;
  /** The invoice's chain pay link (D-08-T08): what the emails and the PDF carry. */
  chain?: {
    status: "active" | "unavailable" | "none" | "not_included" | "paid" | "revoked";
    id?: string;
    url: string | null;
    qr_svg: string | null;
    views: number;
    last_viewed_at: string | null;
  };
  payments: {
    id: string;
    created_at: string;
    succeeded_at: string | null;
    method: string;
    method_detail: string;
    amount: string;
    currency: string;
    status: string;
    revision: string;
    failure_message: string;
    receipt_number: string;
  }[];
  pending: { count: number; amount: string };
  links: {
    id: string;
    hint: string;
    created_at: string;
    expires_at: string | null;
    allow_partial: boolean;
    revoked_at: string | null;
    active: boolean;
    views: number;
    last_viewed_at: string | null;
  }[];
}

const invoiceOnlineUrl = (org: string, invoice: string, suffix = "") =>
  `/api/v1/o/${encodeURIComponent(org)}/invoices/${encodeURIComponent(invoice)}/online-payments${suffix}`;

export const getInvoiceOnline = (org: string, invoice: string): Promise<ApiResult<InvoiceOnline>> =>
  apiRequest<InvoiceOnline>(invoiceOnlineUrl(org, invoice));

export const createPayLink = (
  org: string,
  invoice: string,
  body: { expires_at?: string | null; allow_partial?: boolean },
): Promise<ApiResult<{ link: InvoiceOnline["links"][number]; url: string }>> =>
  apiRequest(invoiceOnlineUrl(org, invoice, "/links"), { method: "POST", body });

export const createChainLink = (org: string, invoice: string): Promise<ApiResult<InvoiceOnline>> =>
  apiRequest<InvoiceOnline>(invoiceOnlineUrl(org, invoice, "/links/chain"), { method: "POST" });

export const payLinkAction = (
  org: string,
  invoice: string,
  link: string,
  action: "revoke" | "regenerate",
): Promise<ApiResult<{ link: InvoiceOnline["links"][number]; url: string | null }>> =>
  apiRequest(invoiceOnlineUrl(org, invoice, `/links/${encodeURIComponent(link)}/${action}`), {
    method: "POST",
  });

/** Pay-link settings (D-08-T06): organisation default, contact override, invoice toggle. */
export interface PayLinkSetting {
  value: boolean | null;
  effective: boolean;
  source: "invoice" | "contact" | "organisation" | "default";
  /** What applies without this level's own choice. */
  inherited: boolean;
}

export type PayLinkScope =
  { kind: "organisation" } | { kind: "contact"; id: string } | { kind: "invoice"; id: string };

const payLinkSettingUrl = (org: string, scope: PayLinkScope) => {
  const base = `/api/v1/o/${encodeURIComponent(org)}`;
  if (scope.kind === "organisation") return `${base}/payments/pay-link-setting`;
  const folder = scope.kind === "contact" ? "contacts" : "invoices";
  return `${base}/${folder}/${encodeURIComponent(scope.id)}/pay-link-setting`;
};

export const getPayLinkSetting = (
  org: string,
  scope: PayLinkScope,
): Promise<ApiResult<PayLinkSetting>> => apiRequest<PayLinkSetting>(payLinkSettingUrl(org, scope));

export const setPayLinkSetting = (
  org: string,
  scope: PayLinkScope,
  value: boolean | null,
): Promise<ApiResult<PayLinkSetting>> =>
  apiRequest<PayLinkSetting>(payLinkSettingUrl(org, scope), {
    method: "PUT",
    body: { include_pay_link: value },
  });

/** Automatic collection settings (P-04-T06 / T08) and the contact's payment methods (P-04-T10). */
export type AutoCollectScope =
  | { kind: "organisation" }
  | { kind: "contact"; id: string }
  | { kind: "recurring"; id: string }
  | { kind: "invoice"; id: string };

export interface AutoCollectSetting {
  value: boolean | null;
  effective: boolean;
  source: "invoice" | "recurring_invoice" | "contact" | "organisation" | "default";
  inherited: boolean;
  retries?: number;
  retry_days?: number;
}

const autoCollectUrl = (org: string, scope: AutoCollectScope) => {
  const base = `/api/v1/o/${encodeURIComponent(org)}`;
  if (scope.kind === "organisation") return `${base}/payments/auto-collect-setting`;
  const folder = { contact: "contacts", recurring: "recurring-invoices", invoice: "invoices" }[
    scope.kind
  ];
  return `${base}/${folder}/${encodeURIComponent(scope.id)}/auto-collect-setting`;
};

export const getAutoCollect = (
  org: string,
  scope: AutoCollectScope,
): Promise<ApiResult<AutoCollectSetting>> =>
  apiRequest<AutoCollectSetting>(autoCollectUrl(org, scope));

export const setAutoCollect = (
  org: string,
  scope: AutoCollectScope,
  body: { auto_collect: boolean | null; retries?: number; retry_days?: number },
): Promise<ApiResult<AutoCollectSetting>> =>
  apiRequest<AutoCollectSetting>(autoCollectUrl(org, scope), { method: "PUT", body });

export interface PaymentMandateRow {
  id: string;
  method: "acss_debit" | "card";
  status: "setup_pending" | "verification_pending" | "active" | "failed" | "revoked" | "removed";
  display_last4: string;
  bank_name: string;
  authorized_at: string | null;
  ended_at: string | null;
  ended_reason: string;
  setup_expires_at: string | null;
}

export interface ContactPaymentMethods {
  available: boolean;
  methods: string[];
  mandates: PaymentMandateRow[];
  auto_collect: AutoCollectSetting;
  collections: {
    invoice: string;
    number: string;
    amount: string;
    status: "scheduled" | "processing" | "succeeded" | "stopped";
    attempts: number;
    next_attempt_on: string | null;
    last_error: string;
    stop_reason: string;
  }[];
}

const methodsUrl = (org: string, contact: string, suffix = "") =>
  `/api/v1/o/${encodeURIComponent(org)}/contacts/${encodeURIComponent(contact)}/payment-methods${suffix}`;

export const getPaymentMethods = (
  org: string,
  contact: string,
): Promise<ApiResult<ContactPaymentMethods>> =>
  apiRequest<ContactPaymentMethods>(methodsUrl(org, contact));

export const sendSetupLink = (
  org: string,
  contact: string,
  email: boolean,
): Promise<ApiResult<ContactPaymentMethods & { url: string }>> =>
  apiRequest(methodsUrl(org, contact, "/setup-link"), { method: "POST", body: { email } });

export const removePaymentMethod = (
  org: string,
  contact: string,
  mandate: string,
): Promise<ApiResult<ContactPaymentMethods>> =>
  apiRequest(methodsUrl(org, contact, `/${encodeURIComponent(mandate)}/remove`), {
    method: "POST",
  });
