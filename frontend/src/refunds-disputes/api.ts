/**
 * Client of refunds & disputes (P-05-T07): `/api/v1/o/<org>/payments/refunds…` and `…/disputes…`.
 * Every call resolves (never throws on an HTTP error); refusals carry `{detail, code}`.
 */
import { apiRequest, type ApiResult } from "@/auth/client";

export type RefundReason = "requested_by_customer" | "duplicate" | "fraudulent" | "other";
export const REFUND_REASONS: RefundReason[] = [
  "requested_by_customer",
  "duplicate",
  "fraudulent",
  "other",
];

export interface Refund {
  id: string;
  created_at: string;
  payment: string;
  invoice: { id: string; number: string };
  customer: string;
  amount: string;
  currency: string;
  reason: RefundReason;
  reason_label: string;
  note: string;
  status: string;
  status_label: string;
  source: "numo9" | "dashboard";
  stripe_refund: string;
  journal: string;
  posted_on: string | null;
  reference: string;
  failure_message: string;
}

export interface PreviewLine {
  account: string;
  contact: string;
  debit: string;
  credit: string;
}

export interface RefundDialogData {
  payment: {
    id: string;
    invoice: string;
    customer: string;
    amount: string;
    currency: string;
    method: string;
    status: string;
    succeeded_at: string | null;
    refunded: string;
    refundable: string;
  };
  amount: string;
  preview: {
    date: string;
    lines: PreviewLine[];
    invoice_balance_after: string;
    reference: string;
    refundable: string;
  };
  can_refund: boolean;
  refused: string;
  may_refund: boolean;
}

export interface Dispute {
  id: string;
  created_at: string;
  payment: string;
  invoice: { id: string; number: string };
  customer: string;
  stripe_dispute: string;
  amount: string;
  currency: string;
  reason: string;
  status: string;
  status_label: string;
  needs_response: boolean;
  evidence_due_by: string | null;
  days_left: number | null;
  evidence_submitted_at: string | null;
  outcome: "" | "won" | "lost";
  fee: string;
  closed_at: string | null;
  loss_journal: string;
  reinstate_journal: string;
}

export interface ChecklistItem {
  key: string;
  label: string;
  available: boolean;
  detail: string;
}

export interface DisputeDetailData extends Dispute {
  checklist: ChecklistItem[];
  added: { name: string; file: string; size: number }[];
  submitted_fields: string[];
  can_respond: boolean;
}

export interface Refusal {
  detail?: string;
  code?: string;
}

export const paymentsBase = (org: string) => `/api/v1/o/${org}/payments`;

export const getRefunds = (org: string): Promise<ApiResult<{ count: number; refunds: Refund[] }>> =>
  apiRequest(`${paymentsBase(org)}/refunds`);

export function getRefundDialog(
  org: string,
  payment: string,
  amount = "",
): Promise<ApiResult<RefundDialogData & Refusal>> {
  const query = new URLSearchParams({ payment });
  if (amount) query.set("amount", amount);
  return apiRequest(`${paymentsBase(org)}/refunds/preview?${query.toString()}`);
}

export const createRefund = (
  org: string,
  body: {
    payment: string;
    amount: string;
    reason: RefundReason;
    note: string;
    request_key: string;
  },
): Promise<ApiResult<Refund & Refusal>> =>
  apiRequest(`${paymentsBase(org)}/refunds`, { method: "POST", body });

export const getDisputes = (
  org: string,
): Promise<ApiResult<{ count: number; needs_response: number; disputes: Dispute[] }>> =>
  apiRequest(`${paymentsBase(org)}/disputes`);

export const getDispute = (
  org: string,
  id: string,
): Promise<ApiResult<DisputeDetailData & Refusal>> =>
  apiRequest(`${paymentsBase(org)}/disputes/${id}`);

export function addDisputeFile(org: string, id: string, file: File): Promise<ApiResult<Refusal>> {
  const form = new FormData();
  form.append("file", file);
  return apiRequest(`${paymentsBase(org)}/disputes/${id}/files`, { method: "POST", body: form });
}

export const submitEvidence = (
  org: string,
  id: string,
  note: string,
): Promise<ApiResult<Dispute & Refusal>> =>
  apiRequest(`${paymentsBase(org)}/disputes/${id}/submit`, { method: "POST", body: { note } });

export const refundsDisputesHref = (org: string) => `/o/${org}/sales/refunds-disputes`;
export const disputeHref = (org: string, id: string) =>
  `${refundsDisputesHref(org)}/disputes/${id}`;

/** The countdown's tone: red under 3 days, amber under 7 (wireframe p05-630). */
export function countdownTone(days: number | null): "danger" | "warning" | "neutral" {
  if (days === null) return "neutral";
  if (days < 3) return "danger";
  if (days < 7) return "warning";
  return "neutral";
}
