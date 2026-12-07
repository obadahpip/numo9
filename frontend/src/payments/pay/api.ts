/** Public pay-page API (P-02-T11): `/api/v1/public/pay/<token>…` — no sign-in. */
import { apiRequest, type ApiResult } from "@/auth/client";

export type PayState = "payable" | "paid" | "void" | "expired" | "revoked" | "draft";

export interface PayPageData {
  /** D-08-T07: a statement link's page lists the open invoices (oldest due first) as lines. */
  kind?: "invoice" | "statement";
  state: PayState;
  organisation: { name: string };
  redirect: boolean;
  allow_partial: boolean;
  invoice: {
    number: string;
    date: string;
    due_date: string | null;
    currency: string;
    customer: string;
    lines: { description: string; quantity: string; unit_price: string; amount: string }[];
    subtotal: string;
    taxes: { name: string; amount: string }[];
    total: string;
    paid: string;
    balance: string;
  } | null;
  superseded: { from: string; to: string; on: string } | null;
  payment: {
    available: boolean;
    unavailable_reason: string;
    publishable_key: string;
    stripe_account: string;
    methods: string[];
    wallets: boolean;
    pending: { count: number; amount: string };
  } | null;
}

export interface IntentData {
  payment: string;
  client_secret: string;
  amount: string;
  currency: string;
}

export interface PaymentStatus {
  status:
    | "requires_payment"
    | "processing"
    | "succeeded"
    | "failed"
    | "canceled"
    | "refunded"
    | "disputed";
  amount: string;
  currency: string;
  method: string;
  failure_message: string;
  receipt_number: string;
  receipt_available: boolean;
  paid_at: string | null;
  balance: string;
}

/** Which public link: an invoice pay link (P-02) or a statement pay link (D-08-T07). */
export type PayScope = "invoice" | "statement";

const base = (token: string, suffix = "", scope: PayScope = "invoice") =>
  `/api/v1/public/${scope === "statement" ? "statement-pay" : "pay"}/${encodeURIComponent(token)}${suffix}`;

export const getPayPage = (
  token: string,
  revision?: string,
  scope: PayScope = "invoice",
): Promise<ApiResult<PayPageData>> =>
  apiRequest<PayPageData>(
    base(token, revision ? `?revision=${encodeURIComponent(revision)}` : "", scope),
  );

export const createIntent = (
  token: string,
  amount?: string,
  scope: PayScope = "invoice",
): Promise<ApiResult<IntentData & { code?: string; detail?: string }>> =>
  apiRequest(base(token, "/intent", scope), { method: "POST", body: amount ? { amount } : {} });

export const confirmCheck = (
  token: string,
  payment: string,
  scope: PayScope = "invoice",
): Promise<ApiResult<{ ok?: boolean; code?: string; detail?: string; page?: PayPageData }>> =>
  apiRequest(base(token, "/confirm", scope), { method: "POST", body: { payment } });

export const getPaymentStatus = (
  token: string,
  payment: string,
  scope: PayScope = "invoice",
): Promise<ApiResult<PaymentStatus>> =>
  apiRequest<PaymentStatus>(base(token, `/status?payment=${encodeURIComponent(payment)}`, scope));

export const receiptUrl = (token: string, payment: string, scope: PayScope = "invoice") =>
  base(token, `/receipt?payment=${encodeURIComponent(payment)}`, scope);
