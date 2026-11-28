/** What a refused reconcile action says to the user (F-05-T12/T13). */
import { formatMoney, type AppLocale } from "@numo9/ui";

import type { FormatMessage } from "@/i18n";

import type { ReconcileRefusal } from "./api";
import { rc } from "./messages";

export function refusalMessage(
  body: ReconcileRefusal | null | undefined,
  fm: FormatMessage,
  money: { locale: AppLocale; currency: string },
): string {
  const code = body?.code;
  if (code === "banking.reconcile.bill_payment_unavailable") return fm(rc.refusedBill);
  if (code === "banking.reconcile.disabled") return fm(rc.refusedDisabled);
  if (code === "banking.reconcile.difference" && typeof body?.difference === "string") {
    return fm(rc.refusedDifference, {
      difference: formatMoney(body.difference.replace(/^-/, ""), money),
    });
  }
  if (body?.detail) return body.detail;
  // A serializer refusal: {field: ["message"]}.
  for (const value of Object.values(body ?? {})) {
    if (Array.isArray(value) && typeof value[0] === "string") return value[0];
  }
  return fm(rc.refusedGeneric);
}
