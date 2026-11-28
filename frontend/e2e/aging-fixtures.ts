/** Aging and control reconciliation answers for the K-03 Playwright suites (shapes of
 * backend/numo9/reports/aged.py, control.py and aging_api.py). */
import type { Page } from "@playwright/test";

import { mockCsrf } from "./auth-helpers";

export const CEDAR = "11111111-1111-4111-8111-111111111111";
export const MAPLE = "22222222-2222-4222-8222-222222222222";
export const BAD_JOURNAL = "33333333-3333-4333-8333-333333333333";

const asOf = { name: "as_of", kind: "date", default: null, choices: [], required: false };
const agingParams = [
  asOf,
  {
    name: "age_by",
    kind: "choice",
    default: null,
    choices: ["due_date", "invoice_date"],
    required: false,
  },
  { name: "buckets", kind: "text", default: null, choices: [], required: false },
];

const report = (over: Record<string, unknown>) => ({
  description: "",
  category: "sales",
  feature: "accounting.reports.read",
  product: "accounting",
  product_name: "Accounting",
  params: agingParams,
  available: true,
  favourite: false,
  ...over,
});

export const AGING_CATALOGUE = {
  categories: [
    {
      key: "sales",
      reports: [
        report({
          id: "aged_receivables_summary",
          slug: "aged-receivables-summary",
          name: "Aged receivables summary",
        }),
        report({
          id: "ar_control_reconciliation",
          slug: "ar-control-reconciliation",
          name: "Accounts receivable reconciliation",
          params: [asOf],
        }),
      ],
    },
  ],
  favourites: [],
  drafts: [],
  published: [],
  custom: [],
};

const header = (title: string) => ({
  title,
  display_name: "Refined Interiors",
  legal_name: "Refined Interiors Inc.",
  period_label: "As at 30 Jun 2026",
  status_label: "",
  basis_label: "",
  book_label: "Accounting book",
});

const row = (key: string, label: string, values: (string | null)[], kind = "row") => ({
  key,
  label,
  kind,
  level: 0,
  values,
  drill: null,
  notes: {},
});

export function bucketColumns(edges: number[]) {
  const columns = [{ key: "current", label: "Current" }];
  let low = 1;
  for (const edge of edges) {
    columns.push({ key: `${low}_${edge}`, label: `${low}–${edge} days` });
    low = edge + 1;
  }
  columns.push({ key: `over_${edges.at(-1)}`, label: `Over ${edges.at(-1)} days` });
  return columns;
}

/** The summary as at 30 June: Cedar 920.50 / 63.00, Maple 224.00 in the oldest bucket shown. */
export function agedSummary(edges: number[] = [30, 60, 90]) {
  const columns = bucketColumns(edges);
  const width = columns.length;
  const cedar = Array<string>(width).fill("0.00");
  cedar[0] = "920.50";
  cedar[1] = "63.00";
  const maple = Array<string>(width).fill("0.00");
  maple[Math.min(3, width - 1)] = "224.00";
  const total = cedar.map((v, i) => (Number(v) + Number(maple[i])).toFixed(2));
  return {
    report: "aged_receivables_summary",
    params: { as_of: "2026-06-30", age_by: "due_date", buckets: edges.join(",") },
    columns: [...columns, { key: "total", label: "Total" }],
    rows: [
      row(`contact:${CEDAR}`, "Cedar Supply Co.", [...cedar, "983.50"]),
      row(`contact:${MAPLE}`, "Maple Hardware Ltd", [...maple, "224.00"]),
    ],
    totals: [row("total", "Total", [...total, "1207.50"], "total")],
    alerts: [],
    header: header("Aged receivables summary"),
    notes: "",
    unplaced_notes: [],
  };
}

export function controlBody(difference: "0.00" | "75.00") {
  const off = difference !== "0.00";
  return {
    report: "ar_control_reconciliation",
    params: { as_of: "2026-06-30" },
    columns: [{ key: "amount", label: "Amount" }],
    rows: [
      row("control", "Accounts receivable control balance", [off ? "1282.50" : "1207.50"]),
      row("subledger", "Open items (sub-ledger)", ["1207.50"]),
      ...(off
        ? [
            row("offending", "Journals on the control account without a contact", [], "section"),
            {
              ...row(`journal:${BAD_JOURNAL}`, "JE-000042 · 15 Jun 2026 · Year-end adjustment", [
                "75.00",
              ]),
              level: 1,
            },
          ]
        : []),
    ],
    totals: [row("difference", "Difference", [difference], "total")],
    alerts: off
      ? [
          {
            code: "reports.control.difference",
            level: "error",
            message:
              "The control account differs from the open items by $75.00. Journals without a contact found: 1.",
          },
        ]
      : [],
    header: header("Accounts receivable reconciliation"),
    notes: "",
    unplaced_notes: [],
  };
}

/** Routes the catalogue, the aging settings (kept in memory) and the runs. */
export async function mockAging(page: Page, options: { difference?: "0.00" | "75.00" } = {}) {
  await mockCsrf(page);
  const state = {
    edges: [30, 60, 90],
    basis: "due_date",
    runs: [] as URL[],
    sent: [] as unknown[],
  };
  await page.route("**/api/v1/o/acme/reports", (r) => r.fulfill({ json: AGING_CATALOGUE }));
  await page.route("**/api/v1/o/acme/reports/aging/settings", async (r) => {
    if (r.request().method() === "PUT") {
      const body = r.request().postDataJSON() as { buckets: number[]; basis: string };
      state.edges = body.buckets;
      state.basis = body.basis;
    }
    return r.fulfill({
      json: { buckets: state.edges, basis: state.basis, columns: bucketColumns(state.edges) },
    });
  });
  await page.route("**/api/v1/o/acme/reports/aging/statements", async (r) => {
    const body = r.request().postDataJSON() as { contacts: string[] };
    state.sent.push(body);
    return r.fulfill({
      status: 202,
      json: { run: "run-1", job: "job-1", contacts: body.contacts.length, status: "queued" },
    });
  });
  await page.route("**/api/v1/o/acme/reports/aged-receivables-summary/run*", (r) => {
    const url = new URL(r.request().url());
    state.runs.push(url);
    const own = url.searchParams.get("buckets");
    const edges = own ? own.split(",").map(Number) : state.edges;
    return r.fulfill({ json: agedSummary(edges) });
  });
  await page.route("**/api/v1/o/acme/reports/ar-control-reconciliation/run*", (r) =>
    r.fulfill({ json: controlBody(options.difference ?? "0.00") }),
  );
  return state;
}
