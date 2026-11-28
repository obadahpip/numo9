/** Fixtures of the supplier credit suites (E-03-T09): the shapes of supplier_credits_api.py. */
import { ACCOUNT, EXPENSE, HST_P, ORG, SUPPLIER, TAX } from "../fixtures";
import type { OpenBill, SupplierCredit } from "./api";

export { serveJson } from "@/banking/fixtures";
export { EXPENSE, ORG, SUPPLIER };

export const CREDIT_ID = "5c5c5c5c-0000-4000-8000-000000000001";
export const BANK_ID = "ba0ba0ba-0000-4000-8000-000000000001";

export const OPEN_BILLS: OpenBill[] = [
  {
    id: "b3b3b3b3-0000-4000-8000-000000000001",
    number: "BILL-0011",
    supplier_invoice_no: "CS-1001",
    date: "2026-06-01",
    due_date: "2026-07-01",
    total: "300.00",
    amount_due: "300.00",
    url: `/o/${ORG}/purchases/bills/b3b3b3b3-0000-4000-8000-000000000001`,
  },
  {
    id: "b3b3b3b3-0000-4000-8000-000000000002",
    number: "BILL-0012",
    supplier_invoice_no: "CS-1002",
    date: "2026-06-10",
    due_date: "2026-07-10",
    total: "200.00",
    amount_due: "200.00",
    url: `/o/${ORG}/purchases/bills/b3b3b3b3-0000-4000-8000-000000000002`,
  },
];

export const credit = (over: Partial<SupplierCredit> = {}): SupplierCredit => ({
  id: CREDIT_ID,
  status: "approved",
  supplier: { id: SUPPLIER, name: "Cedar Supply Co." },
  supplier_reference: "CN-77",
  reference: "",
  date: "2026-06-15",
  total: "400.00",
  amount_applied: "0.00",
  amount_refunded: "0.00",
  remaining: "400.00",
  url: `/o/${ORG}/purchases/supplier-credits/${CREDIT_ID}`,
  bill: null,
  currency: "CAD",
  tax_mode: "no_tax",
  discount_type: "none",
  discount_value: "0.0000",
  notes: "",
  subtotal: "400.00",
  discount_total: "0.00",
  tax_total: "0.00",
  version: 2,
  journal: `/o/${ORG}/accounting/journals/j1`,
  approved_at: "2026-06-15T15:00:00Z",
  lines: [
    {
      id: "scl1",
      position: 0,
      description: "Returned tiles",
      quantity: "1.0000",
      unit_price: "400.0000",
      discount_type: "none",
      discount_value: "0.0000",
      account: { id: EXPENSE, code: "6100", name: "Office supplies" },
      tax_code: { id: HST_P, code: "purchase.ON.standard" },
      tracking: {},
      net: "400.00",
      tax_amount: "0.00",
      amount: "400.00",
    },
  ],
  applications: [],
  refunds: [],
  ...over,
});

/** The editor's reference data and the supplier credit endpoints; `extra` answers first. */
export function creditHandler(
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
      return { body: { results: [{ id: BANK_ID, display_name: "RBC Chequing" }] } };
    if (url.includes("/contacts?"))
      return {
        body: {
          count: 1,
          next_offset: null,
          role_counts: {},
          results: [{ id: SUPPLIER, display_name: "Cedar Supply Co.", roles: ["supplier"] }],
        },
      };
    if (url.includes("/tax/codes")) return { body: { results: [TAX] } };
    if (url.includes("/calculate")) return { status: 503, body: {} };
    if (url.endsWith("/bills")) return { body: { remaining: "400.00", results: OPEN_BILLS } };
    if (url.endsWith("/apply"))
      return {
        body: credit({
          status: "partially_applied",
          amount_applied: "350.00",
          remaining: "50.00",
          version: 3,
          applications: [
            {
              id: "a1",
              date: "2026-06-15",
              amount: "300.00",
              bill: { id: OPEN_BILLS[0]!.id, number: "BILL-0011" },
              url: OPEN_BILLS[0]!.url,
            },
            {
              id: "a2",
              date: "2026-06-15",
              amount: "50.00",
              bill: { id: OPEN_BILLS[1]!.id, number: "BILL-0012" },
              url: OPEN_BILLS[1]!.url,
            },
          ],
        }),
      };
    if (url.endsWith("/refund"))
      return { body: credit({ status: "applied", amount_refunded: "400.00", remaining: "0.00" }) };
    if (url.endsWith("/approve")) return { body: credit() };
    if (url.endsWith("/supplier-credits") && method === "POST")
      return { status: 201, body: credit({ status: "draft", journal: null, version: 1 }) };
    if (url.endsWith(`/supplier-credits/${CREDIT_ID}`) && method === "PATCH")
      return { body: credit({ status: "draft", journal: null }) };
    if (url.endsWith(`/supplier-credits/${CREDIT_ID}`)) return { body: credit() };
    if (url.includes("/supplier-credits"))
      return {
        body: { count: 1, page: 1, pages: 1, counts: {}, results: [credit()] },
      };
    return { status: 404, body: {} };
  };
}
