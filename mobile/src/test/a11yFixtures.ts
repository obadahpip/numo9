// Y-02-T48 / Y-03-T28: API fixtures of the screens audited by src/__tests__/a11y-*.test.tsx whose
// feature tests keep their fixtures inside the test file (shapes copied from those tests and the
// backend serializers), and the lint gate of eslint-plugin-react-native-a11y.
import { spawnSync } from "node:child_process";
import { join } from "node:path";

import type { CaptureItem } from "@/features/capture/review/model";

import { CUSTOMER_IDS } from "./invoiceEditor";
import { BIRCH } from "./more";
import { apiUrl, http, HttpResponse } from "./msw";

const ORG = BIRCH.id;

/** Every product of a full package: no gated card hides a screen's content from the audit. */
export const OWNER_FEATURES = [
  "accounting.core.read",
  "accounting.invoices.read",
  "accounting.invoices.write",
  "accounting.purchase_orders.write",
  "tax.payments.read",
  "tax.payments.write",
  "payroll.core.read",
  "finance.loans.read",
  "inventory.analytics.read",
  "inventory.items.read",
];

// ---------------------------------------------------------------- banking
export function bankTransaction() {
  return {
    id: "t-1",
    kind: "spend",
    bank_account: { id: "bank-petty", name: "Petty Cash" },
    date: "2026-12-16",
    contact: null,
    reference: "",
    tax_mode: "inclusive",
    subtotal: "879.80",
    tax_total: "114.37",
    total: "994.17",
    status: "posted",
    voided_at: null,
    journal: { id: "j", number: "J-0100" },
    override: null,
    lines: [],
  };
}

// ---------------------------------------------------------------- capture
export function captureItem(): CaptureItem {
  const field = (name: string, value: string, band: "high" | "medium" | "low") => ({
    name,
    value,
    raw_text: value,
    confidence: band === "high" ? "0.970" : band === "medium" ? "0.720" : "0.410",
    band,
    source: "ocr",
    corrected: false,
  });
  return {
    id: "c4c4c4c4-0000-4000-8000-000000000001",
    document: {
      id: "d0c00000-0000-4000-8000-000000000001",
      name: "Receipt 2026-12-16 10.42.00.jpg",
      mime: "image/jpeg",
      size: 1000,
    },
    status: "done",
    review_status: "pending",
    error_code: "",
    error_message: "",
    supplier: { id: "5a5a5a5a-0000-4000-8000-000000000001", name: "Canadian Tire" },
    summary: {
      supplier_name: "Canadian Tire",
      date: "2026-12-15",
      total: "45.20",
      currency: "CAD",
      invoice_number: "INV-88",
    },
    band: "low",
    created: null,
    fields: [
      field("supplier_name", "Canadian Tire", "high"),
      field("invoice_number", "INV-88", "high"),
      field("date", "2026-12-15", "medium"),
      field("total", "45.20", "low"),
    ],
    supplier_match: { match: "bn", candidates: [] },
    notes: [],
    duplicates: { existing: null, suspects: [] },
    document_date: "2026-12-15",
  } as unknown as CaptureItem;
}

// ---------------------------------------------------------------- sales: quotes, customers
const QUOTE_IDS = [
  "9a000000-0000-4000-8000-000000000001",
  "9a000000-0000-4000-8000-000000000002",
  "9a000000-0000-4000-8000-000000000003",
];

function quoteRow(id: string, status: string) {
  return {
    id,
    number: `QU-000${id.slice(-1)}`,
    status,
    status_label: status,
    title: "Fleet brake service",
    customer: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
    reference: "",
    date: "2026-10-01",
    expiry_date: "2026-10-31",
    total: "2260.00",
    url: `/o/x/sales/quotes/${id}`,
  };
}

const QUOTES = [
  quoteRow(QUOTE_IDS[0]!, "viewed"),
  quoteRow(QUOTE_IDS[1]!, "expired"),
  quoteRow(QUOTE_IDS[2]!, "accepted"),
];

export function quoteEndpoints() {
  const line = (id: string, position: number, description: string, optional: boolean) => ({
    id,
    position,
    item: null,
    description,
    quantity: optional ? "1.0000" : "20.0000",
    unit_price: optional ? "80.0000" : "100.0000",
    tax_code: optional ? null : { id: "t", code: "HST ON" },
    net: optional ? "80.00" : "2000.00",
    amount: optional ? "80.00" : "2260.00",
    is_optional: optional,
    alternative_group: "",
    selected: optional ? false : null,
    counted: !optional,
  });
  return [
    http.get(apiUrl("/api/v1/o/:org/quotes"), () =>
      HttpResponse.json({
        count: QUOTES.length,
        page: 1,
        pages: 1,
        counts: { draft: 2, sent: 0, viewed: 1, accepted: 1, declined: 0, expired: 1, invoiced: 0 },
        tabs: { all: 5, draft: 2, sent: 1, accepted: 1, declined: 0, expired: 1, invoiced: 0 },
        results: QUOTES,
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/quotes/:id"), ({ params }) => {
      const row = QUOTES.find((q) => q.id === params.id) ?? QUOTES[1]!;
      return HttpResponse.json({
        ...row,
        summary: "",
        currency: "CAD",
        subtotal: "2000.00",
        discount_total: "0.00",
        tax_total: "260.00",
        notes: "",
        decline_reason: "",
        acceptance: null,
        invoice: null,
        superseded_by: null,
        lines: [line("ql-1", 0, "Brake service", false), line("ql-2", 1, "Rotor polish", true)],
      });
    }),
  ];
}

export function contactEndpoints() {
  return [
    http.get(apiUrl("/api/v1/o/:org/contacts/:id"), () =>
      HttpResponse.json({
        id: CUSTOMER_IDS.maple,
        number: "C-0001",
        display_name: "Maple Leaf Supply",
        legal_name: "Maple Leaf Supply Inc.",
        email: "ap@mapleleaf.ca",
        phone: "416-555-0101",
        person: "Jo Maple",
        province: "ON",
        city: "Toronto",
        currency: "CAD",
        roles: ["customer"],
        credit_hold: false,
        addresses: [
          {
            id: "a-1",
            kind: "billing",
            line1: "100 King St W",
            line2: "",
            city: "Toronto",
            province: "ON",
            postal_code: "M5X 1A9",
            country: "CA",
          },
        ],
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/contacts/:id/receivables"), () =>
      HttpResponse.json({
        contact: { id: CUSTOMER_IDS.maple, name: "Maple Leaf Supply" },
        as_of: "2026-06-30",
        currency: "CAD",
        basis: "due_date",
        balance: "983.50",
        current: "920.50",
        overdue: "63.00",
        buckets: [
          { key: "current", label: "Current", amount: "920.50" },
          { key: "1_30", label: "1–30 days", amount: "63.00" },
          { key: "31_60", label: "31–60 days", amount: "0.00" },
          { key: "61_90", label: "61–90 days", amount: "0.00" },
          { key: "over_90", label: "Over 90 days", amount: "0.00" },
        ],
        open_documents: 4,
      }),
    ),
  ];
}

// ---------------------------------------------------------------- tax payments
const TAX = {
  gst: "11111111-0000-4000-8000-000000000001",
  payroll: "11111111-0000-4000-8000-000000000003",
  payrollPayment: "33333333-0000-4000-8000-000000000001",
  paid: "33333333-0000-4000-8000-000000000002",
};

function obligation(id: string, fields: Record<string, unknown>) {
  return {
    id,
    kind: "gst_hst",
    kind_label: "GST/HST",
    agency: "cra",
    agency_label: "Canada Revenue Agency",
    label: "GST/HST — Jul to Sep 2026",
    registration: "reg-1",
    program_account: "123456789RT0001",
    period_start: "2026-07-01",
    period_end: "2026-09-30",
    due_date: "2026-12-21",
    amount_due: "4210.55",
    paid_elsewhere: "0.00",
    amount_paid: "0.00",
    balance: "4210.55",
    status: "owing",
    status_label: "Owing",
    return_filed: true,
    payable: true,
    in_flight: null,
    tab: "owing",
    ...fields,
  };
}

function taxPayment(id: string, status: string) {
  return {
    id,
    status,
    status_label: status,
    amount: "3980.12",
    route: "provider",
    scheduled_for: null,
    initiated_by: { id: "u1", name: "Ada Birch" },
    created_at: "2026-12-10T15:00:00Z",
    obligation: {
      id: TAX.gst,
      label: "GST/HST — Apr to Jun 2026",
      kind: "gst_hst",
      agency: "cra",
      program_account: "123456789RT0001",
      due_date: "2026-07-31",
    },
    currency: "CAD",
    route_label: "Payment provider",
    provider_key: "sandbox",
    provider_ref: "p-1",
    attempt_no: 1,
    confirmation_no: status === "confirmed" ? "RC-88421" : "",
    failure_reason: "",
    source_account: { id: "b1", name: "RBC Chequing" },
    payment_date: "2026-07-28",
    journal: null,
    receipt: null,
    approved_by: null,
    submitted_at: null,
    confirmed_at: null,
    next_step: null,
    posting_error: "",
    bank_file: null,
  };
}

export function taxEndpoints() {
  const obligations = [
    obligation(TAX.gst, {}),
    obligation(TAX.payroll, {
      kind: "payroll_remittance",
      kind_label: "Payroll source deductions",
      label: "Source deductions — November 2026",
      program_account: "123456789RP0001",
      balance: "3120.40",
      payable: false,
      in_flight: { ...taxPayment(TAX.payrollPayment, "submitted"), amount: "3120.40" },
      tab: "in_progress",
    }),
  ];
  const payments = [taxPayment(TAX.payrollPayment, "submitted"), taxPayment(TAX.paid, "confirmed")];
  return [
    http.get(apiUrl("/api/v1/o/:org/tax-payments/obligations/"), () =>
      HttpResponse.json({
        results: obligations,
        counts: { owing: 1, scheduled: 0, in_progress: 1, paid: 0 },
        owing_total: "4210.55",
        gated: [],
        route: { route: "provider", provider_key: "sandbox", label: "Sandbox" },
        bank_accounts: [],
        kinds: [],
        can: { initiate: true, approve: true },
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/tax-payments/payments/"), () =>
      HttpResponse.json({ results: payments }),
    ),
    http.get(apiUrl("/api/v1/o/:org/tax-payments/payments/:id"), ({ params }) => {
      const row = payments.find((p) => p.id === params.id) ?? payments[1]!;
      return HttpResponse.json({
        ...row,
        timeline: [
          {
            from: null,
            from_label: null,
            to: "initiated",
            to_label: "Initiated",
            source: "user",
            source_label: "Person",
            actor: { id: "u1", name: "Ada Birch" },
            note: "",
            at: "2026-07-28T14:00:00Z",
            data: {},
          },
        ],
        can: { approve: false, cancel: false, send: false, retry: false },
      });
    }),
  ];
}

// ---------------------------------------------------------------- inventory
function rankRow(rank: number, code: string, name: string, revenue: string) {
  return {
    rank,
    previous_rank: rank + 1,
    movement: 1,
    item: { id: `item-${code}`, code, name, type: "tracked" },
    qty: String(20 - rank),
    revenue,
    cogs: "10.00",
    margin: "100.00",
    margin_pct: "40.0",
    value: revenue,
    abc: "A",
    trend: Array.from({ length: 12 }, (_, i) => ({
      month: `2026-${String(i + 1).padStart(2, "0")}`,
      qty: String(i),
      revenue: `${i * 10}.00`,
      margin: `${i * 4}.00`,
    })),
  };
}

function suggestion(rule: string, name: string) {
  return {
    rule,
    item: { id: `i-${rule}`, code: rule.toUpperCase(), name },
    location: { id: "loc-1", name: "Main" },
    on_hand: "2",
    available: "2",
    on_order: "0",
    reorder_point: "5",
    reorder_qty: "10",
    max_level: null,
    alert_on: "available",
    eoq: "24",
    eoq_status: "ok",
    eoq_message: "",
    moq: null,
    base_qty: "24",
    qty: "24",
    below: true,
    covered: false,
    supplier: { id: "sup-1", name: "Velo Parts" },
    unit_cost: "3.5000",
    amount: "84.00",
  };
}

export function inventoryEndpoints() {
  return [
    http.get(apiUrl("/api/v1/o/:org/inventory/analytics/rankings"), ({ request }) => {
      const q = new URL(request.url).searchParams;
      const rows = [
        rankRow(1, "CH-100", "Chain lube", "500.00"),
        rankRow(2, "TB-1", "Tire boot", "120.00"),
      ];
      return HttpResponse.json({
        metric: q.get("metric"),
        preset: q.get("preset"),
        period: { from: "2026-10-01", to: "2026-12-31" },
        previous: { from: "2026-07-01", to: "2026-09-30" },
        direction: "top",
        limit: 10,
        as_of: "2026-12-16T15:00:00Z",
        totals: { items: rows.length, qty: "0", revenue: "0.00", cogs: "0.00" },
        abc: {},
        rows,
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/inventory/reorder/suggestions"), () =>
      HttpResponse.json({
        count: 2,
        groups: [
          {
            supplier: { id: "sup-1", name: "Velo Parts" },
            total: "84.00",
            rows: [suggestion("r1", "Chain lube"), suggestion("r3", "Brake pads")],
          },
        ],
      }),
    ),
  ];
}

// ---------------------------------------------------------------- subscription
export function subscriptionEndpoints() {
  const product = (code: string, name: string, featureCount: number) => ({
    code,
    name,
    name_i18n_key: `catalogue.products.${code}`,
    kind: "product",
    kind_label: "",
    status: "active",
    status_label: "Active",
    billable: true,
    sort: 0,
    feature_count: featureCount,
  });
  const feature = (key: string, description: string, productCode: string, packages: string[]) => ({
    key,
    description,
    description_i18n_key: `catalogue.features.${key}`,
    area: key.split(".")[1] ?? "",
    action: key.endsWith(".read") ? "read" : "write",
    is_read_only: key.endsWith(".read"),
    product: productCode,
    product_name: productCode === "payroll" ? "Payroll" : "Accounting",
    packages,
  });
  return [
    http.get(apiUrl("/api/v1/o/:org/billing"), () =>
      HttpResponse.json({
        billing_available: true,
        subscription: {
          status: "active",
          package: { code: "grow", name: "Grow" },
          interval: "month",
          amount_cents: 4900,
          current_period_end: "2027-01-31T05:00:00Z",
          cancel_at_period_end: false,
          payment_method_type: "card",
          grace_until: null,
          paying: true,
        },
        pending_change: null,
        packages: [{ code: "grow", name: "Grow", prices: { month: 4900, year: 49000 } }],
        invoices: [],
      }),
    ),
    http.get(apiUrl("/api/v1/o/:org/package-features"), () =>
      HttpResponse.json({
        products: [product("accounting", "Accounting", 2), product("payroll", "Payroll", 1)],
        packages: [
          { code: "start", name: "Start", products: ["accounting"] },
          { code: "grow", name: "Grow", products: ["accounting", "payroll"] },
        ],
        features: [
          feature("accounting.invoices.write", "Send invoices and reminders", "accounting", [
            "start",
            "grow",
          ]),
          feature("accounting.invoices.read", "See invoices", "accounting", ["start", "grow"]),
          feature("payroll.pay_runs.write", "Run payroll", "payroll", ["grow"]),
        ],
        current_package: "grow",
      }),
    ),
  ];
}

// ---------------------------------------------------------------- notifications, search, settings
function notification(id: string, overrides: Record<string, unknown> = {}) {
  return {
    id,
    category: "approvals",
    category_label: "Approvals",
    title: `Notification ${id}`,
    body: "",
    title_key: "notifications.test",
    params: {},
    link: "",
    read: false,
    read_at: null,
    created_at: "2026-12-16T15:00:00Z",
    ...overrides,
  };
}

export function notificationEndpoints() {
  const results = [
    notification("n-bill", {
      title: "Bill from Maple Supplies awaits your approval",
      link: `/o/${ORG}/purchases/bills/b0000000-0000-4000-8000-000000000001`,
    }),
    notification("n-invoice", {
      category: "reminders",
      category_label: "Reminders",
      title: "Invoice 101 was revised (101-2)",
      read: true,
      read_at: "2026-12-16T15:01:00Z",
    }),
  ];
  return [
    http.get(apiUrl("/api/v1/o/:org/notifications"), () =>
      HttpResponse.json({ results, unread_count: 1, next: null }),
    ),
    http.get(apiUrl("/api/v1/o/:org/notifications/preferences"), () =>
      HttpResponse.json({
        results: [
          ["security", "Security", true],
          ["approvals", "Approvals", false],
          ["reminders", "Reminders", false],
        ].map(([category, label, locked]) => ({
          category,
          category_label: label,
          in_app: true,
          email: true,
          push: true,
          locked,
          is_default: true,
        })),
      }),
    ),
    http.get(apiUrl("/api/v1/mobile/preferences"), () =>
      HttpResponse.json({ show_amounts: false }),
    ),
  ];
}

export function searchEndpoint() {
  return http.get(apiUrl("/api/v1/o/:org/search"), ({ request }) => {
    const q = new URL(request.url).searchParams.get("q") ?? "";
    const record = (
      type: string,
      id: string,
      title: string,
      extra: Record<string, unknown> = {},
    ) => ({
      type,
      id,
      title,
      subtitle: "",
      code: "",
      amount: null,
      date: null,
      url: `/o/${ORG}/x/${id}`,
      locked: false,
      reason: "",
      match: "text",
      ...extra,
    });
    return HttpResponse.json({
      query: q,
      records: [
        record("ledger.journalentry", "j-1", "JE-0042", { amount: "1130.00", date: "2026-12-01" }),
        record("contacts.contact", "c-1", "Cedar Roofing Ltd."),
        record("sales.invoice", "i-1", "Invoice 101", { amount: "2260.00", date: "2026-12-02" }),
        record("payroll.worker", "w-1", "Cedric Roy", {
          locked: true,
          reason: "Included in Payroll",
        }),
      ],
      settings: [
        {
          key: "tax",
          title: "Tax settings",
          url: `/o/${ORG}/settings/tax`,
          locked: false,
          reason: "",
        },
      ],
      reports: [],
      navigation: [],
    });
  });
}

export function settingsEndpoints() {
  return [
    http.get(apiUrl("/api/v1/mobile/preferences"), () =>
      HttpResponse.json({ show_amounts: false }),
    ),
    http.get(apiUrl("/api/v1/mobile/devices"), () =>
      HttpResponse.json({
        results: [
          { id: "dev-this", is_current: true, name: "iPhone 15 · Numo9 1.0.0" },
          { id: "dev-ipad", is_current: false, name: "iPad · Numo9 1.0.0" },
        ].map((d) => ({
          ...d,
          device_id: d.id,
          platform: "ios",
          model: "x",
          os_version: "18",
          app_version: "1.0.0",
          push_enabled: true,
          last_seen_at: "2026-12-16T10:00:00Z",
          created_at: "2026-12-01T10:00:00Z",
        })),
      }),
    ),
    http.get(apiUrl("/api/v1/support/account-deletion"), () =>
      HttpResponse.json(
        {
          detail: "You haven't asked to delete your account.",
          code: "support.account_deletion.none",
        },
        { status: 404 },
      ),
    ),
  ];
}

// ---------------------------------------------------------------- lint gate
const MOBILE = join(__dirname, "..", "..");

/** The code of every owner and employee screen (routes, features, design system, shell). */
export const A11Y_LINT_TARGETS = [
  "app",
  "src/features",
  "src/ui",
  "src/shell",
  "src/errors",
  "src/theme",
];

/**
 * eslint-plugin-react-native-a11y's rules (as configured in eslint.config.js) on `targets`; the
 * messages of severity 2. ESLint runs in its own Node process (its flat config loader uses ESM
 * dynamic import, which Jest's module system does not provide).
 */
export async function lintA11y(targets: readonly string[]): Promise<string[]> {
  const script = `
    const { ESLint } = require("eslint");
    (async () => {
      const eslint = new ESLint({
        cwd: ${JSON.stringify(MOBILE)},
        ruleFilter: ({ ruleId }) => ruleId.startsWith("react-native-a11y/"),
      });
      const results = await eslint.lintFiles(${JSON.stringify(targets)});
      const out = [];
      for (const r of results) for (const m of r.messages) {
        if (m.severity === 2) out.push(r.filePath.replace(${JSON.stringify(MOBILE + "/")}, "") + ":" + m.line + " " + (m.ruleId ?? "parse") + " " + m.message);
      }
      process.stdout.write(JSON.stringify(out));
    })().catch((e) => { process.stderr.write(String(e && e.stack || e)); process.exit(2); });
  `;
  const run = spawnSync(process.execPath, ["-e", script], { cwd: MOBILE, encoding: "utf8" });
  if (run.status !== 0) throw new Error(`eslint failed: ${run.stderr}`);
  return JSON.parse(run.stdout) as string[];
}
