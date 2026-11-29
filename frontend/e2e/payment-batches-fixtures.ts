import { type Page } from "@playwright/test";

/** Batch payments API answers for the E-06 Playwright suites (shapes of
 * numo9/purchases/payments_api.py). */
export const ORG = "acme";
export const BANK = "bbbbbbbb-0000-4000-8000-000000000001";
export const BATCH = "ba7c4000-0000-4000-8000-000000000001";
export const SUPPLIERS = [
  { id: "5a5a5a5a-0000-4000-8000-000000000001", name: "Cedar Supply Co." },
  { id: "5a5a5a5a-0000-4000-8000-000000000002", name: "Maple Hardware Ltd" },
];

export const bankAccount = {
  id: BANK,
  type: "chequing",
  type_label: "Chequing",
  display_name: "Operating chequing",
  institution: "RBC",
  currency: "CAD",
  masked_number: "••••4567",
  ledger_account: { id: "a1", code: "1000", name: "Operating chequing" },
  ledger_balance: "50000.00",
  statement_balance: null,
  statement_balance_date: null,
  is_reconciled_tracking: false,
  is_liability: false,
  archived_at: null,
  transaction_count: 0,
  last_activity: null,
};

/** ``n`` bills awaiting payment, due one day apart from 2026-06-18 (the first ones overdue on
 * 2026-06-20); every fifth one has a 2 % discount ending in 2 days. */
export function candidates(n: number) {
  return Array.from({ length: n }, (_, i) => {
    const owed = (100 + i * 10).toFixed(2);
    const day = String(18 + (i % 12)).padStart(2, "0");
    return {
      id: `b1b1b1b1-0000-4000-8000-${String(i + 1).padStart(12, "0")}`,
      number: `BILL-${String(i + 1).padStart(4, "0")}`,
      supplier_invoice_no: `INV-${i + 1}`,
      supplier: SUPPLIERS[i % 2]!,
      date: "2026-06-01",
      due_date: `2026-06-${day}`,
      total: owed,
      amount_due: owed,
      excluded: null,
      discount:
        i % 5 === 0
          ? {
              amount: (Number(owed) * 0.02).toFixed(2),
              pct: "2.00",
              until: "2026-06-22",
              days_left: 2,
            }
          : null,
      url: `/o/${ORG}/purchases/bills/${i + 1}`,
    };
  });
}

export function batch(over: Record<string, unknown> = {}) {
  return {
    id: BATCH,
    method: "eft",
    status: "draft",
    payment_date: "2026-06-25",
    reference: "June run",
    total: "300.00",
    bank_account: { id: BANK, name: "Operating chequing" },
    file_name: "",
    file_sha256: "",
    file_creation_number: null,
    url: `/o/${ORG}/purchases/payment-batches/${BATCH}`,
    clearing_account: null,
    generated_at: null,
    sent_at: null,
    confirmed_at: null,
    cancelled_at: null,
    cancel_reason: "",
    discount_total: "0.00",
    payments: [
      {
        id: "p1",
        status: "pending",
        amount: "300.00",
        discount: "0.00",
        reference: "June run",
        supplier: SUPPLIERS[0],
        bill: {
          id: "b1",
          number: "BILL-0001",
          supplier_invoice_no: "INV-1",
          due_date: "2026-06-30",
          url: `/o/${ORG}/purchases/bills/b1`,
        },
        cheque: null,
        void_reason: "",
      },
    ],
    cheques: [],
    ...over,
  };
}

export function cheque(n: number, over: Record<string, unknown> = {}) {
  return {
    id: `c4e9e000-0000-4000-8000-${String(n).padStart(12, "0")}`,
    number: String(n).padStart(6, "0"),
    status: "printed",
    stale: false,
    date: "2026-06-25",
    amount: "150.00",
    currency: "CAD",
    payee: SUPPLIERS[0],
    memo: "BILL-0001",
    bank_account: { id: BANK, name: "Operating chequing" },
    batch: BATCH,
    printed_at: "2026-06-25T15:00:00Z",
    cleared_on: null,
    voided_at: null,
    void_reason: "",
    reissue_of: null,
    ...over,
  };
}

export async function mockBankAccounts(page: Page): Promise<void> {
  await page.route(`**/api/v1/o/${ORG}/bank-accounts?*`, (r) =>
    r.fulfill({ json: { results: [bankAccount] } }),
  );
}
