// Y-02-T08…T11 test data in the banking API's shapes (numo9.banking.api / register / tax / ledger).
import { apiUrl, http, HttpResponse } from "@/test/msw";

export function bankAccount(overrides: Record<string, unknown> & { id: string }) {
  return {
    type: "chequing",
    type_label: "Chequing",
    display_name: "RBC Chequing",
    institution: "RBC",
    currency: "CAD",
    masked_number: "•••• 4821",
    ledger_account: { id: `gl-${overrides.id}`, code: "1000", name: "RBC Chequing" },
    ledger_balance: "12500.00",
    currency_balance: null,
    ledger_currency: "CAD",
    statement_balance: null,
    statement_balance_date: null,
    is_reconciled_tracking: false,
    is_liability: false,
    archived_at: null,
    transaction_count: 4,
    last_activity: "2026-12-10",
    ...overrides,
  };
}

export const CHEQUING = bankAccount({ id: "bank-chq" });
export const PETTY = bankAccount({
  id: "bank-petty",
  type: "cash",
  type_label: "Cash / petty cash",
  display_name: "Petty Cash",
  masked_number: "",
  ledger_account: { id: "gl-petty", code: "1010", name: "Petty Cash" },
  ledger_balance: "-994.17",
});
export const VISA = bankAccount({
  id: "bank-visa",
  type: "credit_card",
  type_label: "Credit card",
  display_name: "Business Visa",
  ledger_balance: "-1200.00",
  is_liability: true,
});
export const PETTY_ZERO = { ...PETTY, ledger_balance: "0.00" };

export function bankAccountsEndpoint(accounts: unknown[]) {
  return http.get(apiUrl("/api/v1/o/:org/bank-accounts"), () =>
    HttpResponse.json({ results: accounts }),
  );
}

export function registerRow(n: number, overrides: Record<string, unknown> = {}) {
  return {
    id: `e${n}:1`,
    date: "2026-12-01",
    journal: { id: `e${n}`, number: `J-${n}`, type: "bank" },
    status: "posted",
    contact: null,
    description: `Line ${n}`,
    reference: "",
    transaction: `t${n}`,
    voided: false,
    received: null,
    spent: "10.00",
    balance: "100.00",
    reconciled: false,
    ...overrides,
  };
}

/** The register in pages of 50 (`limit` / `offset`), recording every query. */
export function registerEndpoint(total: number, log: URLSearchParams[] = [], account = CHEQUING) {
  const rows = Array.from({ length: total }, (_, i) => registerRow(i + 1));
  return http.get(apiUrl("/api/v1/o/:org/bank-accounts/:id/register"), ({ request }) => {
    const params = new URL(request.url).searchParams;
    log.push(params);
    const offset = Number(params.get("offset") ?? 0);
    const limit = Number(params.get("limit") ?? total);
    const page = rows.slice(offset, offset + limit);
    const next = offset + page.length;
    return HttpResponse.json({
      account,
      results: page,
      count: total,
      offset,
      next_offset: next < total ? next : null,
    });
  });
}

export const EXPENSES = [
  {
    id: "acc-office",
    code: "6100",
    name: "Office supplies",
    type: "expense",
    subtype: "operating_expense",
    subtype_label: "Operating expense",
    has_children: false,
    is_bank: false,
    status: "active",
    default_tax_key: "",
  },
  {
    id: "acc-parent",
    code: "6000",
    name: "Operating expenses",
    type: "expense",
    subtype: "operating_expense",
    subtype_label: "Operating expense",
    has_children: true,
    is_bank: false,
    status: "active",
    default_tax_key: "",
  },
];
export const REVENUES = [
  {
    id: "acc-sales",
    code: "4000",
    name: "Sales",
    type: "revenue",
    subtype: "revenue",
    subtype_label: "Revenue",
    has_children: false,
    is_bank: false,
    status: "active",
    default_tax_key: "",
  },
];

export function taxCode(code: string, side: string, overrides: Record<string, unknown> = {}) {
  return {
    id: `tc-${code}`,
    code,
    version: 1,
    name: `${code} name`,
    side,
    type: "standard",
    type_label: "Standard",
    province: "ON",
    effective_from: "2016-07-01",
    effective_to: null,
    expired: false,
    archived_at: null,
    rate: "13.000",
    ...overrides,
  };
}

export interface FormLog {
  accounts: string[];
  taxCodes: URLSearchParams[];
  taxDefaults: URLSearchParams[];
}

/** Everything the form reads. */
export function formEndpoints(log: FormLog = { accounts: [], taxCodes: [], taxDefaults: [] }) {
  return [
    http.get(apiUrl("/api/v1/o/:org/accounts"), ({ request }) => {
      const type = new URL(request.url).searchParams.get("type") ?? "";
      log.accounts.push(type);
      return HttpResponse.json({ results: type === "revenue" ? REVENUES : EXPENSES });
    }),
    http.get(apiUrl("/api/v1/o/:org/tax/codes"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      log.taxCodes.push(params);
      const side = params.get("side");
      return HttpResponse.json({
        date: params.get("date"),
        results:
          side === "purchase"
            ? [
                taxCode("HST-ON-P", "purchase"),
                taxCode("GST-P", "purchase", { rate: "5.000" }),
                // A rate that ended: a stale cache must never offer it.
                taxCode("PST-OLD-P", "purchase", { effective_to: "2020-12-31", expired: true }),
              ]
            : [taxCode("HST-ON-S", "sales")],
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/bank-transactions/tax-default"), ({ request }) => {
      const params = new URL(request.url).searchParams;
      log.taxDefaults.push(params);
      const amount = params.get("amount");
      return HttpResponse.json({
        code: params.get("kind") === "spend" ? "HST-ON-P" : "HST-ON-S",
        name: "HST Ontario",
        version: 1,
        source: "account",
        explanation: "x",
        params: {},
        province: "ON",
        flags: [],
        warnings: [],
        taxes: amount ? [{ role: "itc_receivable", amount: "13.00", recoverable: true }] : [],
      });
    }),
    http.get(apiUrl("/api/v1/o/:org/contacts"), () =>
      HttpResponse.json({
        results: [{ id: "ct-staples", display_name: "Staples Canada", roles: ["supplier"] }],
        count: 1,
      }),
    ),
  ];
}
