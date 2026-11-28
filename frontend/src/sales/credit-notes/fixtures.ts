/** Fixtures of the credit note suites (D-06-T09, T10). */
import {
  ACCOUNT,
  CUSTOMER,
  HST_S,
  INVOICE_ID,
  ORG,
  PREVIEW,
  REVENUE,
  TAX,
} from "../invoices/fixtures";
import type { CreditNote, OpenInvoice } from "./api";

export { serveJson } from "@/banking/fixtures";
export { CUSTOMER, INVOICE_ID, ORG, REVENUE };

export const NOTE_ID = "cdcdcdcd-0000-4000-8000-000000000001";
export const BANK_ID = "ba0ba0ba-0000-4000-8000-000000000002";

export const OPEN_INVOICES: OpenInvoice[] = [
  {
    id: "1a1a1a1a-0000-4000-8000-000000000011",
    number: "INV-0011",
    reference: "PO-1",
    date: "2026-06-01",
    due_date: "2026-07-01",
    total: "113.00",
    amount_due: "113.00",
    url: `/o/${ORG}/sales/invoices/1a1a1a1a-0000-4000-8000-000000000011`,
  },
  {
    id: "1a1a1a1a-0000-4000-8000-000000000012",
    number: "INV-0012",
    reference: "PO-2",
    date: "2026-06-10",
    due_date: "2026-07-10",
    total: "226.00",
    amount_due: "226.00",
    url: `/o/${ORG}/sales/invoices/1a1a1a1a-0000-4000-8000-000000000012`,
  },
];

/** The 402 of a package without credit notes (gap-14). */
export const GATED = {
  code: "entitlement.feature_not_in_package",
  detail: "Credit notes are part of Accounting, which isn't in this organisation's package.",
  feature: "accounting.credit_notes.read",
  product: "accounting",
  product_name: "Accounting",
  packages: [{ code: "complete", name: "Complete" }],
};

export const note = (over: Partial<CreditNote> = {}): CreditNote => ({
  id: NOTE_ID,
  number: "CN-0001",
  status: "approved",
  status_label: "Approved",
  customer: { id: CUSTOMER, name: "Maple Leaf Supply Ltd." },
  invoice: null,
  reference: "RMA-12",
  date: "2026-06-15",
  currency: "CAD",
  total: "226.00",
  amount_applied: "0.00",
  amount_refunded: "0.00",
  remaining: "226.00",
  url: `/o/${ORG}/sales/credit-notes/${NOTE_ID}`,
  tax_mode: "exclusive",
  ship_to_country: "",
  ship_to_province: "",
  discount_type: "none",
  discount_value: "0.0000",
  notes: "",
  subtotal: "200.00",
  discount_total: "0.00",
  tax_total: "26.00",
  version: 2,
  journal: `/o/${ORG}/accounting/journals/j9`,
  approved_at: "2026-06-15T15:00:00Z",
  approved_by: "Dana Lee",
  pdf: `/api/v1/o/${ORG}/credit-notes/${NOTE_ID}/pdf`,
  lines: [
    {
      id: "cnl1",
      position: 0,
      item: null,
      description: "Returned chairs",
      quantity: "2.0000",
      unit_price: "100.0000",
      discount_type: "none",
      discount_value: "0.0000",
      account: { id: REVENUE, code: "4000", name: "Sales" },
      tax_code: { id: HST_S, code: "sales.ON.standard" },
      tax_overridden: false,
      tracking: {},
      net: "200.00",
      tax_amount: "26.00",
      amount: "200.00",
    },
  ],
  applications: [],
  refunds: [],
  ...over,
});

const APPLIED = note({
  status: "partially_applied",
  amount_applied: "213.00",
  remaining: "13.00",
  version: 3,
  applications: OPEN_INVOICES.map((invoice, n) => ({
    id: `a${n}`,
    date: "2026-06-15",
    amount: n === 0 ? "113.00" : "100.00",
    invoice: { id: invoice.id, number: invoice.number },
    removed: false,
    url: invoice.url,
  })),
});

/** The editor's reference data and the credit note endpoints; `extra` answers first. */
export function creditNoteHandler(
  calls: { url: string; method: string; body: unknown }[],
  extra?: (url: string, method: string) => { status?: number; body: unknown } | undefined,
) {
  return (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    const special = extra?.(url, method);
    if (special) return special;
    if (url.includes("/accounts?")) return { body: { count: 1, results: [ACCOUNT] } };
    if (url.includes("/bank-accounts"))
      return { body: { results: [{ id: BANK_ID, display_name: "TD Chequing" }] } };
    if (url.includes("/contacts?"))
      return {
        body: {
          count: 1,
          next_offset: null,
          role_counts: {},
          results: [{ id: CUSTOMER, display_name: "Maple Leaf Supply Ltd.", roles: ["customer"] }],
        },
      };
    if (url.includes("/tax/codes")) return { body: { results: [TAX] } };
    if (url.includes("/calculate")) return { status: 503, body: {} };
    if (url.endsWith("/preview"))
      return { body: { journal: PREVIEW.journal, period: PREVIEW.period } };
    if (url.endsWith(`/${NOTE_ID}/invoices`))
      return { body: { remaining: "226.00", usable: true, results: OPEN_INVOICES } };
    if (url.endsWith("/apply")) return { body: APPLIED };
    if (url.endsWith("/refund"))
      return {
        body: note({
          ...APPLIED,
          status: "applied",
          amount_refunded: "13.00",
          remaining: "0.00",
          refunds: [
            {
              id: "r1",
              date: "2026-06-16",
              amount: "13.00",
              reference: "Chq 7",
              bank_account: { id: BANK_ID, name: "TD Chequing" },
              journal: null,
            },
          ],
        }),
      };
    if (url.endsWith("/approve")) return { body: note() };
    if (url.endsWith("/from-invoice"))
      return {
        status: 201,
        body: note({
          status: "draft",
          number: "",
          journal: null,
          invoice: {
            id: INVOICE_ID,
            number: "INV-0001",
            url: `/o/${ORG}/sales/invoices/${INVOICE_ID}`,
          },
        }),
      };
    if (url.endsWith("/credit-notes") && method === "POST")
      return {
        status: 201,
        body: note({ status: "draft", number: "", journal: null, version: 1 }),
      };
    if (url.endsWith(`/credit-notes/${NOTE_ID}`) && method === "PATCH")
      return { body: note({ status: "draft", number: "", journal: null }) };
    if (url.endsWith(`/credit-notes/${NOTE_ID}`)) return { body: note() };
    return { status: 404, body: {} };
  };
}
