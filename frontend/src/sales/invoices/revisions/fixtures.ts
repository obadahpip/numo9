/** Fixtures of the revision suites (D-03b-T18…T22): invoice 101 at 1,130.00 revised to 1,017.00. */
import { INVOICE_ID, ORG, invoice } from "../fixtures";
import type { RevisionDiff, RevisionList, RevisionPreview, RevisionRow } from "./api";

export const posted = (over: Parameters<typeof invoice>[0] = {}) =>
  invoice({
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

export const revised = (over: Parameters<typeof invoice>[0] = {}) =>
  posted({
    number_display: "101-1",
    revision: 1,
    total: "1017.00",
    amount_due: "1017.00",
    subtotal: "900.00",
    tax_total: "117.00",
    version: 5,
    ...over,
  });

export const row = (over: Partial<RevisionRow> = {}): RevisionRow => ({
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
  url: `/o/${ORG}/sales/invoices/${INVOICE_ID}?revision=0`,
  ...over,
});

export const ROW_1 = row({
  id: "r1",
  revision: 1,
  number_display: "101-1",
  total: "1017.00",
  tax_total: "117.00",
  reason: "Price correction",
  created_at: "2026-11-02T15:30:00+00:00",
  issued_on: "2026-11-02",
  journal_reversal: { id: "j1046r", number: "1046" },
  journal_post: { id: "j1047", number: "1047" },
  url: `/o/${ORG}/sales/invoices/${INVOICE_ID}?revision=1`,
});

export const LIST: RevisionList = {
  invoice: INVOICE_ID,
  number: "101",
  version: 5,
  current: 1,
  revisions: [ROW_1, row({ current: false, superseded_at: "2026-11-02T15:30:00+00:00" })],
};

export const PREVIEW: RevisionPreview = {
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
    posts: {
      number: "1046",
      lines: [
        {
          account: "1200",
          name: "Accounts receivable",
          debit: "1017.00",
          credit: "0.00",
          description: "",
        },
        { account: "4000", name: "Sales", debit: "0.00", credit: "900.00", description: "" },
        {
          account: "2200",
          name: "GST/HST payable",
          debit: "0.00",
          credit: "117.00",
          description: "",
        },
      ],
    },
  },
  credit_released: "0.00",
  status_after: "sent",
  late_adjustment: false,
  changes: { "lines[1]": [{}, {}] },
};

export const DIFF: RevisionDiff = {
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
