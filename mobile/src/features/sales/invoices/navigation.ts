// Y-02-T13: the invoice screens' navigation targets — ONE place, so the agent building invoice
// create / send / edit (Y-02-T16…T18) replaces the placeholders behind them without touching the
// list or the detail screen:
//
//   invoiceRoutes.create()            "/invoices/new"           (InvoiceCreateScreen, Y-02-T16)
//   invoiceRoutes.edit(id)            "/invoices/<id>/edit"     (InvoiceEditScreen, Y-02-T18:
//                                                               a draft is edited, a posted
//                                                               invoice is revised — ADR-0006)
//   invoiceRoutes.send(id)            "/invoices/<id>/send"     (InvoiceSendScreen, Y-02-T17)
//   useInvoiceSendAction(invoice)     the action bar's Send (./InvoiceSendSheet: approve & send)
//   invoiceRoutes.detail(id)          "/invoices/<id>"
//   invoiceRoutes.pdf(id, revision?)  "/invoices/<id>/pdf"      (Y-02-T19)
//   invoiceRoutes.revision(id, n)     "/invoices/<id>/revisions/<n>" (superseded, read-only)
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
