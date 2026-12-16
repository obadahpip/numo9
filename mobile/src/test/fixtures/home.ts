// Y-02-T05…T07 test data: GET /api/v1/mobile/home and /api/v1/mobile/needs-you bodies in the
// backend's shapes (numo9.mobile_home.schema), and their MSW handlers.
import { apiUrl, http, HttpResponse } from "@/test/msw";

const META = {
  widget: "w",
  as_of: "2026-12-16",
  computed_at: "2026-12-16T15:42:00Z",
  href: "/o/x/reports",
};

export const ok = <D>(data: D) => ({ state: "ok" as const, data });
export const failed = () => ({
  state: "error" as const,
  error: { code: "mobile.home.section_failed", detail: "This card couldn’t be loaded. Try again." },
});
export const gated = (product_name: string) => ({
  state: "gated" as const,
  gated: {
    feature: "finance.loans.read",
    product: "finance",
    product_name,
    packages: [],
    detail: `This comes with ${product_name}.`,
  },
});

export function month(m: string, inn: string, out: string) {
  const net = (Number(inn) - Number(out)).toFixed(2); // test data only
  return { month: m, start: `${m}-01`, end: `${m}-28`, in: inn, out, net };
}

export const SECTIONS = {
  bank_accounts: ok({
    ...META,
    accounts: [
      {
        id: "a1",
        name: "RBC Chequing",
        code: "1000",
        type: "chequing",
        currency: "CAD",
        balance: "12500.00",
        statement_balance: null,
        statement_date: null,
        in_cash: true,
        negative: false,
        href: "/",
        exception_href: null,
      },
    ],
    total: "12500.00",
    cash_definition: ["chequing"],
    negative: 0,
  }),
  needs_you: ok({ count: 0, counts: {} }),
  money_in_out: ok({
    ...META,
    months: [
      month("2026-07", "8000.00", "7000.00"),
      month("2026-08", "9000.00", "8200.00"),
      month("2026-09", "10100.00", "9900.00"),
      month("2026-10", "12400.00", "9100.00"),
      month("2026-11", "11000.00", "10500.00"),
      month("2026-12", "3000.00", "2000.00"),
    ],
    total_in: "53500.00",
    total_out: "46700.00",
  }),
  invoices_owed: ok({
    ...META,
    total: "4520.00",
    overdue: "1130.00",
    open_count: 3,
    overdue_count: 1,
    buckets: [],
    basis: "due_date",
  }),
  bills_to_pay: ok({
    ...META,
    total: "2260.00",
    overdue: "0.00",
    open_count: 2,
    overdue_count: 0,
    buckets: [],
    basis: "due_date",
  }),
  tax_due: ok({
    ...META,
    count: 2,
    amount: "5400.00",
    overdue: { count: 0, amount: "0.00" },
    items: [],
    refunds_expected: { count: 0, amount: "0.00" },
    next_due: {
      id: "11111111-2222-4333-8444-555555555555",
      label: "GST/HST Oct–Dec 2026",
      kind: "gst_hst",
      due_date: "2026-12-28",
      balance: "3200.00",
      overdue: false,
      href: "/",
    },
  }),
  loans: ok({
    ...META,
    due_this_week: { count: 1, amount: "450.00", items: [] },
    overdue: { count: 0, amount: "0.00", items: [] },
    active: {
      count: 1,
      items: [
        {
          id: "l1",
          label: "Truck loan",
          direction: "borrowed",
          currency: "CAD",
          balance: "18000.00",
          nominal_annual_rate: "6.5",
          next_payment_date: "2026-12-20",
          href: "/",
        },
      ],
    },
  }),
  sku_highlights: ok({
    ...META,
    period: { from: "2026-11-16", to: "2026-12-15" },
    items: [
      {
        rank: 1,
        movement: null,
        item: { code: "OIL-5W30", name: "Synthetic oil" },
        margin: "1250.00",
        margin_pct: "40.0",
      },
    ],
    count: 1,
    total_margin: "1250.00",
    freshness: null,
    low_stock: { open: 2, href: "/" },
  }),
};

export type Sections = Record<string, unknown>;

/** An organisation with nothing yet: every figure is zero. */
export const EMPTY_SECTIONS: Sections = {
  bank_accounts: ok({ ...META, accounts: [], total: "0.00", cash_definition: [], negative: 0 }),
  needs_you: ok({ count: 0, counts: {} }),
  money_in_out: ok({
    ...META,
    months: ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11", "2026-12"].map((m) =>
      month(m, "0.00", "0.00"),
    ),
    total_in: "0.00",
    total_out: "0.00",
  }),
  invoices_owed: ok({
    ...META,
    total: "0.00",
    overdue: "0.00",
    open_count: 0,
    overdue_count: 0,
    buckets: [],
    basis: "due_date",
  }),
  bills_to_pay: ok({
    ...META,
    total: "0.00",
    overdue: "0.00",
    open_count: 0,
    overdue_count: 0,
    buckets: [],
    basis: "due_date",
  }),
  tax_due: ok({
    ...META,
    count: 0,
    amount: "0.00",
    overdue: { count: 0, amount: "0.00" },
    items: [],
    refunds_expected: { count: 0, amount: "0.00" },
    next_due: null,
  }),
  loans: ok({
    ...META,
    due_this_week: { count: 0, amount: "0.00", items: [] },
    overdue: { count: 0, amount: "0.00", items: [] },
    active: { count: 0, items: [] },
  }),
  sku_highlights: ok({
    ...META,
    period: { from: "2026-11-16", to: "2026-12-15" },
    items: [],
    count: 0,
    total_margin: "0.00",
    freshness: null,
    low_stock: { open: 0, href: "/" },
  }),
};

export function homeBody(orgId: string, sections: Sections) {
  return {
    organisation: { id: orgId, name: "Birch Garage" },
    as_of: "2026-12-16",
    computed_at: "2026-12-16T15:42:00Z",
    sections,
  };
}

/** GET /api/v1/mobile/home: `sections` (all) or `retry` (a single card's answer). */
export function homeEndpoint(
  orgId: string,
  sections: Sections | (() => Sections),
  log: string[] = [],
  retry: (name: string) => unknown = () => undefined,
) {
  return http.get(apiUrl("/api/v1/mobile/home"), ({ request }) => {
    const wanted = new URL(request.url).searchParams.get("sections") ?? "";
    log.push(wanted);
    const all = typeof sections === "function" ? sections() : sections;
    if (!wanted.includes(",")) {
      const one = retry(wanted) ?? all[wanted];
      if (one instanceof Response) return one;
      return HttpResponse.json(homeBody(orgId, { [wanted]: one }));
    }
    return HttpResponse.json(homeBody(orgId, all));
  });
}

export function needsYouItem(overrides: Record<string, unknown> & { id: string; type: string }) {
  return {
    priority: 1,
    title: "Staples Canada",
    subtitle: "INV-4471",
    amount: "1250.00",
    currency: "CAD",
    due_date: "2026-12-30",
    overdue: false,
    deep_link: `/org/0b8f1c3e-1111-4111-8111-000000000001/bills/${overrides.id}`,
    web_href: "/",
    meta: {},
    ...overrides,
  };
}

export const NEEDS_YOU_ITEMS = [
  needsYouItem({
    id: "t1",
    type: "tax_due",
    title: "GST/HST Oct–Dec 2026",
    subtitle: "gst_hst",
    amount: "3200.00",
    deep_link: "/org/0b8f1c3e-1111-4111-8111-000000000001/tax-payments/t1",
  }),
  needsYouItem({ id: "b1", type: "bill_approval", title: "Staples Canada" }),
  needsYouItem({ id: "b2", type: "bill_approval", title: "Bell Canada", amount: "89.95" }),
  needsYouItem({
    id: "c1",
    type: "expense_claim_approval",
    title: "Maya Chen",
    amount: "62.40",
    deep_link: "/org/0b8f1c3e-1111-4111-8111-000000000001/expense-claims/c1",
  }),
  needsYouItem({
    id: "r1",
    type: "capture_review",
    title: "Costco receipt",
    amount: null,
    due_date: null,
    deep_link: "/org/0b8f1c3e-1111-4111-8111-000000000001/capture/r1",
  }),
];

export function needsYouEndpoint(items: unknown[] = NEEDS_YOU_ITEMS, log: string[] = []) {
  return http.get(apiUrl("/api/v1/mobile/needs-you"), ({ request }) => {
    log.push(request.headers.get("X-Numo9-Org") ?? "");
    return HttpResponse.json({
      as_of: "2026-12-16",
      count: items.length,
      counts: {},
      sources: {
        tax_due: "ok",
        bill_approval: "ok",
        expense_claim_approval: "ok",
        invoice_revised: "ok",
        capture_review: "ok",
      },
      results: items,
    });
  });
}
