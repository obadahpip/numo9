/** Fixtures of the payments received suites (D-05-T09–T11): the shapes of payments_api.py. */
import type { CreditDetail, OpenInvoice, Payment } from "./api";

export { serveJson } from "@/banking/fixtures";

export const ORG = "0a0a0a0a-0000-4000-8000-000000000001";
export const CUSTOMER = "c0c0c0c0-0000-4000-8000-000000000001";
export const BANK_ID = "ba0ba0ba-0000-4000-8000-000000000001";
export const PAYMENT_ID = "9a9a9a9a-0000-4000-8000-000000000001";
export const CREDIT_ID = "cc0cc0cc-0000-4000-8000-000000000001";

const invoiceUrl = (id: string) => `/o/${ORG}/sales/invoices/${id}`;

export const OPEN_INVOICES: OpenInvoice[] = [
  {
    id: "1a1a1a1a-0000-4000-8000-000000000001",
    number: "INV-0101",
    status: "sent",
    reference: "PO-1",
    date: "2026-05-01",
    due_date: "2026-05-31",
    total: "113.00",
    amount_due: "113.00",
    suggested: "0.00",
    url: invoiceUrl("1a1a1a1a-0000-4000-8000-000000000001"),
  },
  {
    id: "1a1a1a1a-0000-4000-8000-000000000002",
    number: "INV-0102",
    status: "partially_paid",
    reference: "",
    date: "2026-05-15",
    due_date: "2026-06-14",
    total: "226.00",
    amount_due: "200.00",
    suggested: "0.00",
    url: invoiceUrl("1a1a1a1a-0000-4000-8000-000000000002"),
  },
  {
    id: "1a1a1a1a-0000-4000-8000-000000000003",
    number: "INV-0103",
    status: "sent",
    reference: "",
    date: "2026-06-01",
    due_date: "2026-07-01",
    total: "339.00",
    amount_due: "339.00",
    suggested: "0.00",
    url: invoiceUrl("1a1a1a1a-0000-4000-8000-000000000003"),
  },
];

export const payment = (over: Partial<Payment> = {}): Payment => ({
  id: PAYMENT_ID,
  status: "posted",
  status_label: "Posted",
  customer: { id: CUSTOMER, name: "Maple Dental" },
  bank_account: { id: BANK_ID, name: "RBC Chequing" },
  date: "2026-06-15",
  amount: "652.00",
  allocated: "652.00",
  credit: "0.00",
  unallocated: "0.00",
  currency: "CAD",
  reference: "Cheque 1042",
  url: `/o/${ORG}/sales/payments/${PAYMENT_ID}`,
  journal: `/o/${ORG}/accounting/journals/j1`,
  version: 1,
  allocations: OPEN_INVOICES.map((invoice, index) => ({
    id: `al${index}`,
    date: "2026-06-15",
    amount: invoice.amount_due,
    invoice: { id: invoice.id, number: invoice.number, url: invoice.url },
    removed_at: null,
  })),
  credits: [],
  reconciled: null,
  ...over,
});

export const credit = (over: Partial<CreditDetail> = {}): CreditDetail => ({
  id: CREDIT_ID,
  source: "overpayment",
  source_label: "Overpayment",
  customer: { id: CUSTOMER, name: "Maple Dental" },
  date: "2026-06-10",
  amount: "150.00",
  applied: "0.00",
  refunded: "0.00",
  remaining: "150.00",
  currency: "CAD",
  payment: {
    id: PAYMENT_ID,
    reference: "Cheque 1042",
    url: `/o/${ORG}/sales/payments/${PAYMENT_ID}`,
  },
  url: `/o/${ORG}/sales/customer-credits?credit=${CREDIT_ID}`,
  applications: [],
  refunds: [],
  ...over,
});

export type Call = { url: string; method: string; body: unknown };
export type Extra = (url: string, method: string) => { status?: number; body: unknown } | undefined;

/** The screens' reference data and the payment / credit endpoints; `extra` answers first. */
export function paymentHandler(calls: Call[], extra?: Extra) {
  return (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    const special = extra?.(url, method);
    if (special) return special;
    if (url.includes("/bank-accounts"))
      return { body: { results: [{ id: BANK_ID, display_name: "RBC Chequing" }] } };
    if (url.includes("/contacts?"))
      return {
        body: {
          count: 1,
          next_offset: null,
          role_counts: {},
          results: [{ id: CUSTOMER, display_name: "Maple Dental", roles: ["customer"] }],
        },
      };
    if (url.includes("/payments-received/open-invoices"))
      return {
        body: {
          customer: { id: CUSTOMER, name: "Maple Dental" },
          credit_available: "0.00",
          results: OPEN_INVOICES,
        },
      };
    if (url.endsWith("/payments-received") && method === "POST")
      return { status: 201, body: payment() };
    if (url.includes(`/payments-received/${PAYMENT_ID}`) && method === "DELETE")
      return { body: payment({ status: "void", allocated: "0.00" }) };
    if (url.endsWith(`/payments-received/${PAYMENT_ID}`)) return { body: payment() };
    if (url.includes("/payments-received"))
      return {
        body: { count: 1, page: 1, pages: 1, counts: { posted: 1, void: 0 }, results: [payment()] },
      };
    return { status: 404, body: {} };
  };
}
