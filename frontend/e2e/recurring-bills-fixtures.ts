import type { Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";
import { EXPENSE, SUPPLIER } from "./bills-fixtures";

/** Mocks of the recurring bill suites (E-03-T08): the API shapes of purchases/recurring_api.py. */
export { EXPENSE, SUPPLIER };
export const ORG = "acme";
export const TEMPLATE = "3d3d3d3d-0000-4000-8000-000000000001";
export const DATES = [
  "2026-07-15",
  "2026-08-15",
  "2026-09-15",
  "2026-10-15",
  "2026-11-15",
  "2026-12-15",
];

const account = {
  id: EXPENSE,
  code: "6100",
  name: "Office supplies",
  type: "expense",
  subtype: "operating_expense",
  subtype_label: "",
  system_role: "",
  is_bank: false,
  depth: 1,
  has_children: false,
  require_contact: false,
  require_tracking: false,
  require_attachment: false,
  default_tax_key: "",
};

const line = {
  position: 0,
  description: "Rent — {{month}} {{year}}",
  quantity: "1.0000",
  unit_price: "2500.0000",
  discount_type: "none",
  discount_value: "0.0000",
  account: { id: EXPENSE, code: "6100", name: "Office supplies" },
  tax_code: null,
  tracking: {},
};

export function row(over: Record<string, unknown> = {}) {
  return {
    id: TEMPLATE,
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
    last_run: null,
    paused: false,
    generated: 0,
    skipped: 0,
    url: `/o/${ORG}/purchases/recurring-bills/${TEMPLATE}`,
    ...over,
  };
}

export function savedTemplate(over: Record<string, unknown> = {}) {
  return {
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
    lines: [{ id: "rbl1", ...line }],
    ...over,
  };
}

export const NEXT_BILL = {
  date: "2026-07-15",
  due_date: "2026-08-14",
  supplier: { id: SUPPLIER, name: "Cedar Supply Co." },
  supplier_invoice_no: "RENT-July-2026",
  reference: "Rent July",
  notes: "",
  tax_mode: "exclusive",
  discount_type: "none",
  discount_value: "0.0000",
  subtotal: "2500.00",
  discount_total: "0.00",
  tax_total: "0.00",
  total: "2500.00",
  lines: [
    {
      ...line,
      description: "Rent — July 2026",
      net: "2500.00",
      tax_amount: "0.00",
      amount: "2500.00",
    },
  ],
  period: { start: "2026-07-15", end: "2026-08-14" },
  skip: null,
};

export interface RecurringBillState {
  current: Record<string, unknown>;
  posts: { path: string; body: Record<string, unknown> }[];
}

export async function mockRecurringBills(page: Page, initial = savedTemplate()) {
  await mockCsrf(page);
  const state: RecurringBillState = { current: initial, posts: [] };
  await page.route(`**/api/v1/o/${ORG}/accounts?*`, (r) =>
    r.fulfill({ json: { count: 1, results: [account] } }),
  );
  await page.route(`**/api/v1/o/${ORG}/contacts?*`, (r) =>
    r.fulfill({
      json: {
        count: 1,
        next_offset: null,
        role_counts: {},
        results: [{ id: SUPPLIER, display_name: "Cedar Supply Co.", roles: ["supplier"] }],
      },
    }),
  );
  await page.route(`**/api/v1/o/${ORG}/tax/codes*`, (r) => r.fulfill({ json: { results: [] } }));
  await page.route(`**/api/v1/o/${ORG}/recurring-bills**`, async (r) => {
    const url = new URL(r.request().url());
    const path = url.pathname.replace(`/api/v1/o/${ORG}/recurring-bills`, "");
    const method = r.request().method();
    if (path === "/schedule") return r.fulfill({ json: { dates: DATES } });
    if (path.endsWith("/preview"))
      return r.fulfill({ json: { bill: NEXT_BILL, dates: DATES, status: "active" } });
    if (path.endsWith("/history"))
      return r.fulfill({
        json: { count: 0, page: 1, pages: 1, counts: { created: 0, skipped: 0 }, results: [] },
      });
    if (method === "POST" || method === "PATCH") {
      const body = (r.request().postDataJSON() ?? {}) as Record<string, unknown>;
      state.posts.push({ path: `${method} ${path}`, body });
      if (path === "") {
        state.current = savedTemplate({ ...body, supplier: row().supplier, lines: [line] });
        return r.fulfill({ status: 201, json: state.current });
      }
      if (path.endsWith("/pause"))
        state.current = { ...state.current, paused: true, status: "paused" };
      if (path.endsWith("/resume"))
        state.current = { ...state.current, paused: false, status: "active" };
      return r.fulfill({ json: state.current });
    }
    if (path === "")
      return r.fulfill({
        json: {
          count: 1,
          page: 1,
          pages: 1,
          counts: { active: 1, paused: 0, ended: 0 },
          results: [row()],
        },
      });
    return r.fulfill({ json: state.current });
  });
  return state;
}
