/**
 * Tax-payment status chip (G-09-T28): the shared status vocabulary (`STATUS_TONES`, §3.1-3 —
 * same tone everywhere) with the word always shown, never colour alone.
 */
import { StatusBadge } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";

import type { ObligationStatus, PaymentStatus } from "./api";
import { sm } from "./messages";

export function TaxStatusChip({
  status,
  className,
}: Readonly<{ status: ObligationStatus | PaymentStatus; className?: string }>) {
  const fm = useFormatMessage();
  return <StatusBadge status={status} label={fm(sm[status])} className={className} />;
}
