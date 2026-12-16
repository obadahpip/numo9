// Y-02-T13: the invoice screens' navigation targets — ONE place, so the agent building invoice
// create / send / edit (Y-02-T16…T18) replaces the placeholders behind them without touching the
// list or the detail screen:
//
//   invoiceRoutes.create()            "/invoices/new"           (InvoiceCreateScreen, placeholder)
//   invoiceRoutes.edit(id)            "/invoices/<id>/edit"     (InvoiceEditScreen, placeholder:
//                                                               a draft is edited, a posted
//                                                               invoice is revised — ADR-0006)
//   invoiceRoutes.send(id)            "/invoices/<id>/send"     (InvoiceSendScreen, placeholder)
//   useInvoiceSendAction(invoice)     the action bar's Send button (hook — replace its body with
//                                     the approve-and-send confirm sheet of Y-02-T17)
//   invoiceRoutes.detail(id)          "/invoices/<id>"
//   invoiceRoutes.pdf(id, revision?)  "/invoices/<id>/pdf"      (Y-02-T19)
//   invoiceRoutes.revision(id, n)     "/invoices/<id>/revisions/<n>" (superseded, read-only)
import { useRouter } from "expo-router";
import { useCallback } from "react";

import type { InvoiceDetail } from "./api";

export const invoiceRoutes = {
  list: () => "/sales" as const,
  create: () => "/invoices/new" as const,
  detail: (id: string, revision?: number) =>
    revision === undefined ? `/invoices/${id}` : `/invoices/${id}?revision=${revision}`,
  edit: (id: string) => `/invoices/${id}/edit`,
  send: (id: string) => `/invoices/${id}/send`,
  pdf: (id: string, revision?: number) =>
    revision === undefined ? `/invoices/${id}/pdf` : `/invoices/${id}/pdf?revision=${revision}`,
  revision: (id: string, revision: number) => `/invoices/${id}/revisions/${revision}`,
};

/** Statuses Send applies to: a draft (approve and send) or a posted invoice not paid / void. */
const SENDABLE = new Set(["draft", "approved", "sent", "partially_paid"]);

export interface InvoiceSendAction {
  /** Show the Send button (status; permissions are checked by the action bar). */
  visible: boolean;
  /** Start sending — today: open the send screen placeholder (Y-02-T17 replaces it). */
  start: () => void;
}

/**
 * The action bar's Send. PLACEHOLDER (Y-02-T17): pushes `/invoices/<id>/send`. The next agent
 * replaces the body with the approve-and-send confirm sheet (total, contact email, language,
 * online-only) and keeps the signature.
 */
export function useInvoiceSendAction(invoice: InvoiceDetail | undefined): InvoiceSendAction {
  const router = useRouter();
  const id = invoice?.id;
  const start = useCallback(() => {
    if (id) router.push(invoiceRoutes.send(id));
  }, [id, router]);
  return { visible: !!invoice && SENDABLE.has(invoice.status), start };
}
