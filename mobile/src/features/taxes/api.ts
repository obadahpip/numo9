// Y-02-T35: the G-09 tax-payment endpoints the app reads (backend numo9/taxpayments/api.py; the
// OpenAPI document types them as plain objects, so the shapes are declared here — the same fields
// as the web client, frontend/src/tax/payments/api.ts). Read-only: paying happens on the web.
import { useQuery } from "@tanstack/react-query";

import { unwrap } from "@/api";
import { orgKey, STALE_TIMES, userKey } from "@/query";
import { useApi } from "@/shell/api";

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

export interface Person {
  id: string;
  name: string;
}

export interface PaymentSummary {
  id: string;
  status: PaymentStatus;
  status_label: string;
  amount: string;
  route: string;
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

export interface Gate {
  product: string;
  product_name: string;
  feature: string;
  hidden: number;
}

export interface ObligationList {
  results: Obligation[];
  counts: Record<Tab, number>;
  owing_total: string;
  gated: Gate[];
  can: { initiate: boolean; approve: boolean };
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
  confirmation_no: string;
  failure_reason: string;
  source_account: { id: string; name: string } | null;
  payment_date: string | null;
  submitted_at: string | null;
  confirmed_at: string | null;
}

export interface TimelineEvent {
  from: PaymentStatus | null;
  to: PaymentStatus;
  to_label: string;
  source_label: string;
  actor: Person | null;
  note: string;
  at: string;
}

export interface PaymentDetail extends Payment {
  timeline: TimelineEvent[];
  can: { retry: boolean; cancel: boolean; approve: boolean };
}

export interface PaymentList {
  results: Payment[];
}

export const obligationsKey = (org: string) => orgKey(org, "tax-payments", "obligations");
export const paymentsKey = (org: string) => orgKey(org, "tax-payments", "payments");
export const paymentKey = (org: string, id: string) => orgKey(org, "tax-payments", "payment", id);

export function useObligations(org: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? obligationsKey(org) : userKey("tax-payments", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/tax-payments/obligations/", {
          params: { path: { org: org as string } },
        }),
      )) as unknown as ObligationList,
    enabled: Boolean(org) && enabled,
    staleTime: STALE_TIMES.list,
  });
}

/** Every payment, newest first — the Paid tab's confirmation numbers come from these. */
export function usePayments(org: string | null, enabled = true) {
  const api = useApi();
  return useQuery({
    queryKey: org ? paymentsKey(org) : userKey("tax-payments", "payments", "none"),
    queryFn: async () => {
      const body = (await unwrap(
        api.GET("/api/v1/o/{org}/tax-payments/payments/", {
          params: { path: { org: org as string } },
        }),
      )) as unknown as PaymentList | Payment[];
      return Array.isArray(body) ? body : body.results;
    },
    enabled: Boolean(org) && enabled,
    staleTime: STALE_TIMES.list,
  });
}

export function usePayment(org: string | null, id: string | undefined) {
  const api = useApi();
  return useQuery({
    queryKey: org && id ? paymentKey(org, id) : userKey("tax-payments", "payment", "none"),
    queryFn: async () =>
      (await unwrap(
        api.GET("/api/v1/o/{org}/tax-payments/payments/{public_id}", {
          params: { path: { org: org as string, public_id: id as string } },
        }),
      )) as unknown as PaymentDetail,
    enabled: Boolean(org && id),
    staleTime: STALE_TIMES.detail,
  });
}

/** The newest confirmed payment of each obligation (its confirmation number on the Paid tab). */
export function confirmedByObligation(payments: readonly Payment[]): Map<string, Payment> {
  const found = new Map<string, Payment>();
  for (const payment of payments) {
    if (payment.status === "confirmed" && !found.has(payment.obligation.id)) {
      found.set(payment.obligation.id, payment);
    }
  }
  return found;
}
