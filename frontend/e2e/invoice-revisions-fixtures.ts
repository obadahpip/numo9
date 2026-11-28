import type { Page } from "@playwright/test";

import { INVOICE, ORG, mockInvoiceEditor, savedInvoice } from "./invoices-fixtures";

/**
 * Mocks of the invoice revision suites (D-03b-T18…T23): invoice 101 (CAD 1,130.00, sent) and the
 * revisions API of `backend/numo9/sales/revisions_api.py` — saving makes 101-1 at 1,017.00.
 */
export { INVOICE, ORG };

export const posted = (over: Record<string, unknown> = {}) =>
  savedInvoice({
    number: "101",
    number_display: "101",
    revision: 0,
    status: "sent",
    status_label: "Sent",
    total: "1130.00",
    amount_due: "1130.00",
    subtotal: "1000.00",
    tax_total: "130.00",
    version: 4,
    journal: `/o/${ORG}/accounting/journals/j1045`,
    ...over,
  });

export const revisionRow = (over: Record<string, unknown> = {}) => ({
  id: "r0",
  revision: 0,
  number_display: "101",
  current: true,
  total: "1130.00",
  tax_total: "130.00",
  reason: "",
  created_at: "2026-10-26T14:00:00+00:00",
  created_by: "Dana Fox",
  issued_on: "2026-10-26",
  superseded_at: null,
  journal_reversal: null,
  journal_post: { id: "j1045", number: "1045" },
  url: `/o/${ORG}/sales/invoices/${INVOICE}?revision=0`,
  ...over,
});

export const PREVIEW = {
  revision: 1,
  number_display: "101-1",
  totals: {
    subtotal: { before: "1000.00", after: "900.00", delta: "-100.00" },
    tax_total: { before: "130.00", after: "117.00", delta: "-13.00" },
    total: { before: "1130.00", after: "1017.00", delta: "-113.00" },
  },
  ar: {
    customer: { id: "c1", name: "Acme" },
    before: "1130.00",
    after: "1017.00",
    delta: "-113.00",
  },
  tax: [{ account: "2200", name: "GST/HST payable", role: "gst_hst_payable", delta: "-13.00" }],
  journals: {
    reverses: { id: "j1045", number: "1045" },
    posts: { number: "1046", lines: [] },
  },
  credit_released: "0.00",
  status_after: "sent",
  late_adjustment: false,
  changes: {},
};

export const DIFF = {
  revision: 1,
  number_display: "101-1",
  against: 0,
  against_number: "101",
  header: { total: { before: "1130.00", after: "1017.00" } },
  lines: [
    {
      line: 1,
      change: "changed",
      before: { description: "Design consultation", quantity: "10.00", amount: "1000.00" },
      after: { description: "Design consultation", quantity: "9.00", amount: "900.00" },
    },
  ],
  taxes: { hst_on: { before: "130.00", after: "117.00", name: "HST (ON)" } },
  totals: {
    total: { before: "1130.00", after: "1017.00", delta: "-113.00" },
    tax_total: { before: "130.00", after: "117.00", delta: "-13.00" },
  },
};

export interface RevisionState {
  invoice: Record<string, unknown>;
  rows: Record<string, unknown>[];
  saves: { body: Record<string, unknown>; ifMatch: string | undefined }[];
  previews: number;
  /** Answer the next save (or preview) with this instead: a conflict, a refusal. */
  refuse?: { status: number; json: Record<string, unknown> };
}

/** `shared`: one server for two browser contexts (two editors of the same invoice). */
export async function mockRevisions(page: Page, initial = posted(), shared?: RevisionState) {
  const editor = await mockInvoiceEditor(page, initial);
  const state: RevisionState = shared ?? {
    invoice: initial,
    rows: [revisionRow()],
    saves: [],
    previews: 0,
  };
  await page.route(`**/api/v1/o/${ORG}/invoices/${INVOICE}`, (r) =>
    r.fulfill({ json: state.invoice, headers: { ETag: `"v${String(state.invoice.version)}"` } }),
  );
  await page.route(`**/api/v1/o/${ORG}/invoices/${INVOICE}/revisions**`, async (r) => {
    const path = new URL(r.request().url()).pathname;
    const method = r.request().method();
    if (method === "GET" && path.endsWith("/diff")) return r.fulfill({ json: DIFF });
    if (method === "GET") {
      return r.fulfill({
        json: {
          invoice: INVOICE,
          number: "101",
          version: state.invoice.version,
          current: state.invoice.revision,
          revisions: [...state.rows].reverse(),
        },
      });
    }
    // The version the editor opened (If-Match) is stale: someone else saved first.
    const opened = r.request().headers()["if-match"];
    if (opened && opened !== `"v${String(state.invoice.version)}"`) {
      return r.fulfill({
        status: 409,
        json: {
          code: "sales.revision.conflict",
          detail: "Someone else revised 101 since you opened it: reload it to see their changes.",
          version: state.invoice.version,
        },
      });
    }
    if (state.refuse) {
      const answer = state.refuse;
      if (!path.endsWith("/preview")) state.refuse = undefined;
      return r.fulfill({ status: answer.status, json: answer.json });
    }
    if (path.endsWith("/preview")) {
      state.previews += 1;
      return r.fulfill({ json: PREVIEW });
    }
    const body = (r.request().postDataJSON() ?? {}) as Record<string, unknown>;
    state.saves.push({ body, ifMatch: r.request().headers()["if-match"] });
    const row = revisionRow({
      id: "r1",
      revision: 1,
      number_display: "101-1",
      total: "1017.00",
      tax_total: "117.00",
      reason: body.reason,
      created_at: "2026-11-02T15:30:00+00:00",
      issued_on: "2026-11-02",
      journal_reversal: { id: "j1046", number: "1046" },
      journal_post: { id: "j1047", number: "1047" },
      url: `/o/${ORG}/sales/invoices/${INVOICE}?revision=1`,
    });
    state.rows = [
      { ...state.rows[0], current: false, superseded_at: "2026-11-02T15:30:00+00:00" },
      row,
    ];
    state.invoice = posted({
      number_display: "101-1",
      revision: 1,
      total: "1017.00",
      amount_due: "1017.00",
      subtotal: "900.00",
      tax_total: "117.00",
      version: 5,
    });
    editor.current = state.invoice;
    return r.fulfill({ status: 201, json: { revision: row, invoice: state.invoice } });
  });
  return state;
}
