// Y-02-T12: invoice statuses as the web names them — the web catalogue's own messages
// (`sales.invoice.status.*`, `sales.invoiceList.*`), never a second set of labels. The chip carries
// text + icon (never colour alone); "Overdue" is the web list's tab name.
import { useT } from "@/i18n";
import type { StatusTone } from "@/ui";

import type { InvoiceStatus } from "./api";

const STATUS_KEYS: Record<InvoiceStatus, string> = {
  draft: "draft",
  awaiting_approval: "awaitingApproval",
  approved: "approved",
  sent: "sent",
  partially_paid: "partiallyPaid",
  paid: "paid",
  void: "void",
};

const TONES: Record<InvoiceStatus, StatusTone> = {
  draft: "neutral",
  awaiting_approval: "warning",
  approved: "info",
  sent: "info",
  partially_paid: "info",
  paid: "success",
  void: "neutral",
};

export interface StatusChipModel {
  label: string;
  tone: StatusTone;
}

/** Status → chip label (the web's) and tone; overdue invoices show the web's "Overdue". */
export function useInvoiceStatus() {
  const tStatus = useT("sales.invoice.status");
  const t = useT("mobileInvoices.status");
  return (status: string, overdue = false): StatusChipModel => {
    if (overdue) return { label: t("overdue"), tone: "danger" };
    const known = status in STATUS_KEYS ? (status as InvoiceStatus) : null;
    return known
      ? { label: tStatus(STATUS_KEYS[known]), tone: TONES[known] }
      : { label: status, tone: "neutral" };
  };
}

/** Open (posted, owing) statuses — overdue is computed by the server for list rows. */
export const OPEN_STATUSES: ReadonlySet<string> = new Set(["approved", "sent", "partially_paid"]);
