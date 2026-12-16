// Y-02-T12…T21: invoice fixtures and MSW handlers in the backend's shapes (sales.invoices_api,
// revisions_api, payments.invoice_api, reminders_api) — Birch Garage's invoice 101 revised to
// 101-1 (1,130.00 → 1,017.00), a USD invoice, a paid one, a draft.
import type {
  InvoiceDetail,
  InvoiceListPage,
  InvoiceRow,
  ListTab,
  OnlinePayments,
  RevisionDiff,
  RevisionList,
} from "@/features/sales/invoices/api";

import { apiUrl, http, HttpResponse } from "./msw";

export const INVOICE_IDS = {
  revised: "a1111111-1111-4111-8111-000000000101",
  usd: "a1111111-1111-4111-8111-000000000102",
  paid: "a1111111-1111-4111-8111-000000000103",
  draft: "a1111111-1111-4111-8111-000000000104",
} as const;

export function invoiceRow(overrides: Partial<InvoiceRow> = {}): InvoiceRow {
  return {
    kind: "invoice",
    id: INVOICE_IDS.revised,
    number: "101",
    number_display: "101-1",
    revision: 1,
    revised: true,
    overdue: false,
    status: "sent",
    status_label: "Sent",
    customer: { id: "c-1", name: "Maple Leaf Supply" },
    reference: "PO 7781",
    date: "2026-11-02",
    due_date: "2026-12-02",
    total: "1017.00",
    amount_paid: "0.00",
    amount_due: "1017.00",
    currency: "CAD",
    ...overrides,
  };
}

export const ROWS: InvoiceRow[] = [
  invoiceRow(),
  invoiceRow({
    id: INVOICE_IDS.usd,
    number: "102",
    number_display: "102",
    revision: 0,
    revised: false,
    overdue: true,
    customer: { id: "c-2", name: "Lakeside Outfitters" },
    total: "250.00",
    amount_due: "250.00",
    currency: "USD",
    due_date: "2026-11-15",
  }),
  invoiceRow({
    id: INVOICE_IDS.paid,
    number: "103",
    number_display: "103",
    revision: 0,
    revised: false,
    status: "paid",
    status_label: "Paid",
    customer: { id: "c-3", name: "Birch Bakery" },
    total: "113.00",
    amount_paid: "113.00",
    amount_due: "0.00",
  }),
  invoiceRow({
    id: INVOICE_IDS.draft,
    number: "",
    number_display: "",
    revision: null,
    revised: false,
    status: "draft",
    status_label: "Draft",
    customer: { id: "c-4", name: "Cedar Cafe" },
    total: "339.00",
    amount_due: "339.00",
  }),
];

/** The tabs block of the list response — the web list's numbers. */
export const TABS = [
  { key: "all", label: "All", count: 4, amount: "1719.00", gated: false },
  { key: "draft", label: "Draft", count: 1, amount: "339.00", gated: false },
  { key: "awaiting_approval", label: "Awaiting approval", count: 0, amount: "0.00", gated: false },
  { key: "awaiting_payment", label: "Awaiting payment", count: 2, amount: "1267.00", gated: false },
  { key: "overdue", label: "Overdue", count: 1, amount: "250.00", gated: false },
  { key: "paid", label: "Paid", count: 1, amount: "113.00", gated: false },
  { key: "credit_notes", label: "Credit notes", count: 0, amount: "0.00", gated: false },
  { key: "void", label: "Void", count: 0, amount: "0.00", gated: false },
  { key: "revised", label: "Revised", count: 1, amount: "1017.00", gated: false },
];

const IN_TAB: Record<ListTab, (row: InvoiceRow) => boolean> = {
  all: () => true,
  draft: (r) => r.status === "draft",
  awaiting_payment: (r) => ["approved", "sent", "partially_paid"].includes(r.status),
  overdue: (r) => r.overdue,
  paid: (r) => r.status === "paid",
  revised: (r) => r.revised,
};

export interface ListRequest {
  tab: string;
  q: string;
  page: number;
}

/** GET /o/{org}/invoices: filters by tab and q like the server; `pageSize` pages `rows`. */
export function invoiceListEndpoint(
  options: { rows?: InvoiceRow[]; pageSize?: number; requests?: ListRequest[] } = {},
) {
  const { rows = ROWS, pageSize = 50, requests = [] } = options;
  return http.get(apiUrl("/api/v1/o/:org/invoices"), ({ request }) => {
    const url = new URL(request.url);
    const tab = (url.searchParams.get("tab") ?? "all") as ListTab;
    const q = (url.searchParams.get("q") ?? "").toLowerCase();
    const page = Number(url.searchParams.get("page") ?? "1");
    requests.push({ tab, q, page });
    const matching = rows
      .filter(IN_TAB[tab] ?? (() => true))
      .filter(
        (r) =>
          !q ||
          r.number_display.toLowerCase().includes(q) ||
          r.customer.name.toLowerCase().includes(q),
      );
    const body: InvoiceListPage = {
      count: matching.length,
      page,
      pages: Math.max(1, Math.ceil(matching.length / pageSize)),
      page_size: pageSize,
      tab,
      as_of: "2026-12-16",
      tabs: TABS,
      results: matching.slice((page - 1) * pageSize, page * pageSize),
    };
    return HttpResponse.json(body);
  });
}

export function invoiceDetail(overrides: Partial<InvoiceDetail> = {}): InvoiceDetail {
  const { kind: _kind, revised: _revised, overdue: _overdue, ...row } = invoiceRow();
  return {
    ...row,
    due_date: "2027-01-02",
    version: 3,
    subtotal: "900.00",
    discount_total: "0.00",
    tax_total: "117.00",
    tax_mode: "exclusive",
    notes: "",
    submitted_at: null,
    approved_at: "2026-11-02T14:00:00Z",
    approved_by: "Ada Birch",
    sent_at: "2026-11-02T14:05:00Z",
    voided_at: null,
    pdf: `/api/v1/o/x/invoices/${INVOICE_IDS.revised}/pdf`,
    lines: [
      {
        id: "l-1",
        position: 1,
        item: { id: "i-1", name: "Brake service" },
        description: "Brake service",
        quantity: "9.0000",
        unit_price: "100.0000",
        discount_type: "none",
        discount_value: "0.0000",
        tax_code: { id: "t-1", code: "HST-ON" },
        net: "900.00",
        tax_amount: "117.00",
        amount: "1017.00",
      },
    ],
    taxes: [{ key: "hst_on", name: "HST (ON) 13 %", amount: "117.00" }],
    payments: [],
    disputed: false,
    ...overrides,
  };
}

export const REVISIONS: RevisionList = {
  invoice: INVOICE_IDS.revised,
  number: "101",
  version: 3,
  current: 1,
  revisions: [
    {
      id: "r-1",
      revision: 1,
      number_display: "101-1",
      current: true,
      total: "1017.00",
      tax_total: "117.00",
      reason: "Price correction",
      created_at: "2026-11-20T15:00:00Z",
      created_by: "Ada Birch",
      issued_on: "2026-11-20",
      superseded_at: null,
    },
    {
      id: "r-0",
      revision: 0,
      number_display: "101",
      current: false,
      total: "1130.00",
      tax_total: "130.00",
      reason: "",
      created_at: "2026-11-02T14:00:00Z",
      created_by: "Ada Birch",
      issued_on: "2026-11-02",
      superseded_at: "2026-11-20T15:00:00Z",
    },
  ],
};

export const DIFF_1: RevisionDiff = {
  revision: 1,
  number_display: "101-1",
  against: 0,
  against_number: "101",
  header: { total: { before: "1130.00", after: "1017.00" } },
  lines: [
    {
      line: 1,
      change: "changed",
      before: {
        description: "Brake service",
        quantity: "10",
        unit: "100.00",
        tax_code: "HST",
        amount: "1000.00",
      },
      after: {
        description: "Brake service",
        quantity: "9",
        unit: "100.00",
        tax_code: "HST",
        amount: "900.00",
      },
    },
  ],
  taxes: { hst_on: { before: "130.00", after: "117.00", name: "HST (ON) 13 %" } },
  totals: {
    total: { before: "1130.00", after: "1017.00", delta: "-113.00" },
    tax_total: { before: "130.00", after: "117.00", delta: "-13.00" },
  },
};

export function onlinePayments(chain: Partial<OnlinePayments["chain"]> = {}, available = true) {
  return {
    available,
    chain: {
      status: "active",
      id: "pl-1",
      url: "https://app.numo9.ca/pay/chain-token-abc",
      views: 2,
      ...chain,
    },
  } satisfies OnlinePayments;
}

export const ALL_PERMISSIONS = [
  "sales.invoices.view",
  "sales.invoices.write",
  "sales.invoices.approve",
  "sales.invoices.send",
];

/** The detail screen's endpoints for one invoice (override any with `server.use` after). */
export function invoiceEndpoints(
  options: {
    detail?: InvoiceDetail | (() => InvoiceDetail);
    revisions?: RevisionList;
    permissions?: string[];
    online?: OnlinePayments;
    reminders?: Record<string, unknown>;
  } = {},
) {
  const {
    detail = invoiceDetail(),
    revisions = REVISIONS,
    permissions = ALL_PERMISSIONS,
    online = onlinePayments(),
    reminders = {
      paused: false,
      disputed: false,
      eligible: true,
      reason: "",
      amount_due: "1017.00",
      log: [],
    },
  } = options;
  return [
    http.get(apiUrl("/api/v1/o/:org/my-permissions"), () => HttpResponse.json({ permissions })),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id"), () =>
      HttpResponse.json(typeof detail === "function" ? detail() : detail),
    ),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/revisions"), () => HttpResponse.json(revisions)),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/revisions/:n/diff"), () =>
      HttpResponse.json(DIFF_1),
    ),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/online-payments"), () =>
      HttpResponse.json(online),
    ),
    http.get(apiUrl("/api/v1/o/:org/invoices/:id/reminders"), () => HttpResponse.json(reminders)),
  ];
}
