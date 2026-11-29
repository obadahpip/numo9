/** Organisation home answers for the K-05 Playwright suites (shapes of
 * backend/numo9/dashboard/api.py, data.py and attention.py). */
import type { Page, Route } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

const LIBRARY = [
  ["bank_cash", "Bank & cash balances", "accounting.banking.read", "accounting"],
  ["cash_in_out", "Cash in and out", "accounting.banking.read", "accounting"],
  ["invoices_owed", "Invoices owed to you", "accounting.sales_invoices.read", "accounting"],
  ["bills_to_pay", "Bills to pay", "accounting.bills.read", "accounting"],
  ["deadlines", "Tax and filing deadlines", "tax.returns.read", "tax"],
  ["pnl_snapshot", "Profit and loss", "@core", ""],
  ["account_watchlist", "Account watchlist", "@core", ""],
  ["exceptions", "Exceptions", "@core", ""],
  ["approvals", "Awaiting my approval", "@core", ""],
] as const;

export const OWNER_DEFAULT = [
  "bank_cash",
  "cash_in_out",
  "invoices_owed",
  "bills_to_pay",
  "deadlines",
  "pnl_snapshot",
  "approvals",
  "exceptions",
];

function info(key: string, gated: Set<string>) {
  const [, name, feature, product] = LIBRARY.find(([k]) => k === key)!;
  return {
    key,
    name,
    description: `${name} description`,
    feature,
    product,
    product_name: product === "tax" ? "Tax" : product ? "Accounting" : "",
    state: gated.has(key) ? "gated" : "available",
    settings_schema: {},
  };
}

export function layoutBody(keys: string[], gated = new Set<string>()) {
  return {
    role: "owner",
    customised: false,
    widgets: keys.map((key) => ({ ...info(key, gated), settings: {} })),
    library: LIBRARY.map(([key]) => ({ ...info(key, gated), on_dashboard: keys.includes(key) })),
    as_of: "2026-07-31",
  };
}

const stamp = { as_of: "2026-07-31", computed_at: "2026-07-31T18:14:00Z" };

export function bankCash(over: Record<string, unknown> = {}) {
  return {
    widget: "bank_cash",
    ...stamp,
    accounts: [
      {
        id: "b1",
        name: "RBC Chequing",
        code: "1000",
        type: "chequing",
        currency: "CAD",
        balance: "18420.16",
        statement_balance: "18100.00",
        statement_date: "2026-07-28",
        in_cash: true,
        negative: false,
        href: "/o/acme/banking/b1",
        exception_href: null,
      },
      {
        id: "b2",
        name: "Petty cash",
        code: "1015",
        type: "cash",
        currency: "CAD",
        balance: "-994.17",
        statement_balance: null,
        statement_date: null,
        in_cash: true,
        negative: true,
        href: "/o/acme/banking/b2",
        exception_href: "/o/acme/accounting/assurance?rule=NEG_CASH&account=1015",
      },
      {
        id: "b3",
        name: "Visa 4471",
        code: "2100",
        type: "credit_card",
        currency: "CAD",
        balance: "-2310.00",
        statement_balance: null,
        statement_date: null,
        in_cash: false,
        negative: false,
        href: "/o/acme/banking/b3",
        exception_href: null,
      },
    ],
    total: "17425.99",
    cash_definition: ["chequing", "savings", "cash"],
    negative: 1,
    href: "/o/acme/reports/cash-flow?preset=this_financial_year",
    ...over,
  };
}

const months = ["2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07"];

export function widgetAnswer(key: string, empty = false): Record<string, unknown> {
  switch (key) {
    case "bank_cash":
      return empty ? bankCash({ accounts: [], total: "0.00", negative: 0 }) : bankCash();
    case "cash_in_out":
      return {
        widget: key,
        ...stamp,
        months: months.map((m) => ({
          month: m,
          start: `${m}-01`,
          end: `${m}-28`,
          in: empty ? "0.00" : "12000.00",
          out: empty ? "0.00" : "9500.00",
          net: empty ? "0.00" : "2500.00",
        })),
        total_in: empty ? "0.00" : "72000.00",
        total_out: empty ? "0.00" : "57000.00",
        href: "/o/acme/reports/cash-flow-direct",
      };
    case "invoices_owed":
    case "bills_to_pay":
      return {
        widget: key,
        ...stamp,
        total: empty ? "0.00" : "4275.25",
        overdue: empty ? "0.00" : "1275.25",
        open_count: empty ? 0 : 5,
        overdue_count: empty ? 0 : 2,
        buckets: ["current", "1_30", "31_60", "61_90", "over_90"].map((b, i) => ({
          key: b,
          label: b,
          amount: empty ? "0.00" : i === 0 ? "3000.00" : i === 1 ? "1275.25" : "0.00",
          count: 0,
        })),
        basis: "due_date",
        href: `/o/acme/reports/${key === "bills_to_pay" ? "aged-payables" : "aged-receivables"}-summary`,
      };
    case "pnl_snapshot":
      return {
        widget: key,
        ...stamp,
        period: "mtd",
        date_from: "2026-07-01",
        date_to: "2026-07-31",
        income: empty ? "0.00" : "24100.00",
        expenses: empty ? "0.00" : "17950.40",
        net: empty ? "0.00" : "6149.60",
        href: "/o/acme/reports/profit-and-loss",
      };
    case "account_watchlist":
      return { widget: key, ...stamp, accounts: [], href: "/o/acme/reports/trial-balance" };
    case "exceptions":
      return {
        widget: key,
        ...stamp,
        severities: ["critical", "warning", "info"].map((s) => ({
          severity: s,
          count: empty ? 0 : s === "critical" ? 1 : 2,
          href: `/o/acme/accounting/assurance?severity=${s}`,
        })),
        total: empty ? 0 : 5,
        attention: empty ? 0 : 3,
        score: 80,
        href: "/o/acme/accounting/assurance",
      };
    case "approvals":
      return {
        widget: key,
        ...stamp,
        kinds: empty
          ? []
          : [
              {
                kind: "bill",
                label: "Bills",
                count: 2,
                can_approve: 2,
                href: "/o/acme/approvals?kind=bill",
              },
            ],
        waiting: empty ? 0 : 2,
        total: empty ? 0 : 2,
        href: "/o/acme/approvals",
      };
    case "deadlines":
      return {
        widget: key,
        ...stamp,
        items: [],
        next: null,
        overdue: 0,
        due_soon: 0,
      };
    default:
      return { widget: key, ...stamp };
  }
}

export interface DashboardMock {
  keys: string[];
  saved: string[][];
  calls: Record<string, number>;
}

/**
 * Routes the layout (kept in memory: PUT saves it, reset restores the owner default) and each
 * widget: `failOnce` answers 500 the first time, `gated` 402 with the gate.
 */
export async function mockDashboard(
  page: Page,
  options: { keys?: string[]; failOnce?: string[]; gated?: string[]; empty?: boolean } = {},
): Promise<DashboardMock> {
  await mockCsrf(page);
  const gated = new Set(options.gated ?? []);
  const failing = new Set(options.failOnce ?? []);
  const state: DashboardMock = { keys: options.keys ?? [...OWNER_DEFAULT], saved: [], calls: {} };
  await page.route("**/api/v1/o/acme/bank-accounts*", (r) =>
    r.fulfill({ json: { results: [{ id: "b1" }] } }),
  );
  await page.route("**/api/v1/o/acme/dashboard", async (route: Route) => {
    if (route.request().method() === "PUT") {
      const body = route.request().postDataJSON() as { widgets: { key: string }[] };
      state.keys = body.widgets.map((w) => w.key);
      state.saved.push(state.keys);
    }
    return route.fulfill({ json: layoutBody(state.keys, gated) });
  });
  await page.route("**/api/v1/o/acme/dashboard/reset", (route) => {
    state.keys = [...OWNER_DEFAULT];
    return route.fulfill({ json: layoutBody(state.keys, gated) });
  });
  await page.route("**/api/v1/o/acme/dashboard/widgets/*", (route) => {
    const key = new URL(route.request().url()).pathname.split("/").at(-1)!;
    state.calls[key] = (state.calls[key] ?? 0) + 1;
    if (gated.has(key)) {
      return route.fulfill({
        status: 402,
        json: {
          code: "dashboard.widget.gated",
          gated: true,
          widget: key,
          product: "tax",
          product_name: "Tax",
          packages: [{ code: "complete", name: "Complete" }],
        },
      });
    }
    if (failing.has(key) && state.calls[key] === 1) {
      return route.fulfill({
        status: 500,
        headers: { "X-Request-ID": "web-5f1c9e2a7b3d4e10" },
        json: { detail: "boom" },
      });
    }
    return route.fulfill({ json: widgetAnswer(key, options.empty) });
  });
  return state;
}
