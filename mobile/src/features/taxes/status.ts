// Y-02-T35: tax-payment status chips — the web's words (mobileMore.taxes.status mirrors the web
// catalogue's tax.payments.status, a test keeps them equal) and the web's tones (packages/ui
// StatusBadge STATUS_TONES for the G-09 statuses), the word always shown, never colour alone.
import type { StatusTone } from "@/ui";

import type { ObligationStatus, PaymentStatus } from "./api";

export type TaxStatus = ObligationStatus | PaymentStatus;

/** API status → message key (the web catalogue's keys: camelCase). */
export const STATUS_KEYS: Record<TaxStatus, string> = {
  owing: "owing",
  partly_paid: "partlyPaid",
  paid: "paid",
  refund_expected: "refundExpected",
  nothing_owing: "nothingOwing",
  scheduled: "scheduled",
  awaiting_approval: "awaitingApproval",
  initiated: "initiated",
  submitted: "submitted",
  confirmed: "confirmed",
  failed: "failed",
  cancelled: "cancelled",
  needs_review: "needsReview",
};

/** Same tones as the web (packages/ui/src/primitives/StatusBadge.tsx). */
export const STATUS_TONES: Record<TaxStatus, StatusTone> = {
  owing: "warning",
  partly_paid: "accent",
  paid: "success",
  refund_expected: "info",
  nothing_owing: "neutral",
  scheduled: "info",
  awaiting_approval: "warning",
  initiated: "info",
  submitted: "info",
  confirmed: "success",
  failed: "danger",
  cancelled: "neutral",
  needs_review: "warning",
};

export function statusKey(status: string): string {
  return STATUS_KEYS[status as TaxStatus] ?? status;
}

export function statusTone(status: string): StatusTone {
  return STATUS_TONES[status as TaxStatus] ?? "neutral";
}
