/** Fixtures of the recurring bill suites (E-03-T08): the shapes of purchases/recurring_api.py. */
import { ACCOUNT, EXPENSE, HST_P, ORG, SUPPLIER, TAX } from "../fixtures";
import type {
  RecurringBillPreview,
  RecurringBillRow,
  RecurringBillRun,
  RecurringBillTemplate,
} from "./api";

export { serveJson } from "@/banking/fixtures";
export { EXPENSE, ORG, SUPPLIER };

export const TEMPLATE_ID = "3d3d3d3d-0000-4000-8000-000000000001";

export const row = (over: Partial<RecurringBillRow> = {}): RecurringBillRow => ({
  id: TEMPLATE_ID,
  name: "Office rent",
  status: "active",
  supplier: { id: SUPPLIER, name: "Cedar Supply Co." },
  supplier_invoice_no: "RENT-{{month}}-{{year}}",
  reference: "Rent {{month}}",
  mode: "draft",
  rrule: "FREQ=MONTHLY;INTERVAL=1",
  start_date: "2026-06-15",
  end_date: null,
  next_run: "2026-07-15",
  last_run: "2026-06-15",
  paused: false,
  generated: 1,
  skipped: 1,
  url: `/o/${ORG}/purchases/recurring-bills/${TEMPLATE_ID}`,
  ...over,
});

export const template = (over: Partial<RecurringBillTemplate> = {}): RecurringBillTemplate => ({
  ...row(),
  terms: null,
  currency: "CAD",
  tax_mode: "exclusive",
  discount_type: "none",
  discount_value: "0.0000",
  department: "",
  notes: "",
  version: 1,
  created_by: "Dana Lee",
  unknown_placeholders: [],
  lines: [
    {
      id: "rbl1",
      position: 0,
      description: "Rent — {{month}} {{year}}",
      quantity: "1.0000",
      unit_price: "2500.0000",
      discount_type: "none",
      discount_value: "0.0000",
      account: { id: EXPENSE, code: "6100", name: "Office supplies" },
      tax_code: { id: HST_P, code: "purchase.ON.standard" },
      tracking: {},
    },
  ],
  ...over,
});

export const PREVIEW: RecurringBillPreview = {
  bill: {
    date: "2026-07-15",
    due_date: "2026-08-14",
    supplier: { id: SUPPLIER, name: "Cedar Supply Co." },
    supplier_invoice_no: "RENT-July-2026",
    reference: "Rent July",
    notes: "",
    tax_mode: "exclusive",
    subtotal: "2500.00",
    discount_total: "0.00",
    tax_total: "325.00",
    total: "2825.00",
    lines: [
      {
        position: 0,
        description: "Rent — July 2026",
        quantity: "1.0000",
        unit_price: "2500.0000",
        discount_type: "none",
        discount_value: "0.0000",
        account: { id: EXPENSE, code: "6100", name: "Office supplies" },
        tax_code: { id: HST_P, code: "purchase.ON.standard" },
        tracking: {},
        net: "2500.00",
        tax_amount: "325.00",
        amount: "2500.00",
      },
    ],
    period: { start: "2026-07-15", end: "2026-08-14" },
    skip: null,
  },
  dates: ["2026-07-15", "2026-08-15", "2026-09-15", "2026-10-15", "2026-11-15", "2026-12-15"],
  status: "active",
};

export const RUNS: RecurringBillRun[] = [
  {
    date: "2026-06-15",
    status: "created",
    code: "",
    message: "",
    version: 1,
    bill: {
      id: "b2b2b2b2-0000-4000-8000-000000000001",
      number: "",
      supplier_invoice_no: "RENT-June-2026",
      status: "draft",
      total: "2825.00",
      url: `/o/${ORG}/purchases/bills/b2b2b2b2-0000-4000-8000-000000000001`,
    },
  },
  {
    date: "2026-05-15",
    status: "skipped",
    code: "lock.violation",
    message: "The AP lock date is 31 May 2026.",
    version: 1,
    bill: null,
  },
];

/** The editor's reference data and the recurring bill endpoints; `extra` answers first. */
export function recurringBillHandler(
  calls: { url: string; method: string; body: unknown }[],
  extra?: (url: string, method: string) => { status?: number; body: unknown } | undefined,
) {
  return (url: string, init?: RequestInit) => {
    const method = init?.method ?? "GET";
    calls.push({ url, method, body: init?.body ? JSON.parse(String(init.body)) : null });
    const special = extra?.(url, method);
    if (special) return special;
    if (url.includes("/accounts?")) return { body: { count: 1, results: [ACCOUNT] } };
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
    if (url.endsWith("/recurring-bills/schedule")) return { body: { dates: PREVIEW.dates } };
    if (url.includes("/preview")) return { body: PREVIEW };
    if (url.includes("/history"))
      return {
        body: { count: 2, page: 1, pages: 1, counts: { created: 1, skipped: 1 }, results: RUNS },
      };
    if (url.endsWith("/pause")) return { body: template({ paused: true, status: "paused" }) };
    if (url.endsWith("/resume")) return { body: template() };
    if (url.endsWith("/recurring-bills") && method === "POST")
      return { status: 201, body: template() };
    if (url.endsWith(`/recurring-bills/${TEMPLATE_ID}`) && method === "PATCH")
      return { body: template({ version: 2 }) };
    if (url.endsWith(`/recurring-bills/${TEMPLATE_ID}`)) return { body: template() };
    if (url.includes("/recurring-bills"))
      return {
        body: {
          count: 1,
          page: 1,
          pages: 1,
          counts: { active: 1, paused: 0, ended: 0 },
          results: [row()],
        },
      };
    return { status: 404, body: {} };
  };
}
