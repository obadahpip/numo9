/**
 * GIFI mapper and export fixtures for component tests and Playwright (G-07-T09, T10): the
 * deliverable's tax-book fixture (backend tests/gifi_helpers.t2_year) — total assets 128,300.25 =
 * total liabilities 68,499.99 + equity 59,800.26, net income 29,800.26 — plus a new "Meals – team
 * lunches" expense without a GIFI code (suggested 8523) that blocks the export.
 */
import type { ExportPreview, GifiSection, MappedAccount, Mappings, Schedule141 } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const YEAR_END = "2026-12-31";

export function account(values: Partial<MappedAccount> = {}): MappedAccount {
  return {
    id: "a0000000-0000-4000-8000-000000006010",
    code: "6010",
    name: "Meals and entertainment",
    type: "expense",
    subtype: "operating_expense",
    status: "active",
    parent: null,
    gifi: { code: "8523", description: "Meals and entertainment" },
    source: "account",
    effective_from: null,
    inherited_from: null,
    suggestion: null,
    amount: "1200.25",
    blocks_export: false,
    ...values,
  };
}

export const LUNCHES = account({
  id: "a0000000-0000-4000-8000-000000006995",
  code: "6995",
  name: "Meals – team lunches",
  gifi: null,
  source: "none",
  suggestion: { code: "8523", description: "Meals and entertainment", rule: "keyword" },
  amount: "40.00",
  blocks_export: true,
});

export const SUNDRY = account({
  id: "a0000000-0000-4000-8000-000000006996",
  code: "6996",
  name: "Sundry",
  gifi: null,
  source: "none",
  suggestion: { code: "9270", description: "Other expenses", rule: "type" },
  amount: "0.00",
});

export const CLIENT_MEALS = account({
  id: "a0000000-0000-4000-8000-000000006011",
  code: "6011",
  name: "Client meals",
  parent: "a0000000-0000-4000-8000-000000006010",
  source: "inherited",
  inherited_from: { id: "a0000000-0000-4000-8000-000000006010", code: "6010" },
  amount: "0.00",
});

export function mappings(values: Partial<Mappings> = {}): Mappings {
  return {
    date: YEAR_END,
    unmapped_count: 2,
    blocker_count: 1,
    accounts: [account(), CLIENT_MEALS, LUNCHES, SUNDRY],
    ...values,
  };
}

/** After mapping the two unmapped accounts. */
export function allMapped(): Mappings {
  return mappings({
    unmapped_count: 0,
    blocker_count: 0,
    accounts: [
      account(),
      CLIENT_MEALS,
      {
        ...LUNCHES,
        gifi: { code: "8523", description: "Meals and entertainment" },
        source: "account",
        suggestion: null,
        blocks_export: false,
      },
      {
        ...SUNDRY,
        gifi: { code: "9270", description: "Other expenses" },
        source: "account",
        suggestion: null,
      },
    ],
  });
}

export const SECTIONS: GifiSection[] = [
  {
    schedule: 125,
    section: "operating_expenses",
    label: "Operating expenses",
    codes: [
      { code: "8523", description: "Meals and entertainment" },
      { code: "9270", description: "Other expenses" },
    ],
  },
];

export function schedule141(values: Partial<Schedule141> = {}): Schedule141 {
  return {
    year_end: YEAR_END,
    saved: false,
    practice: "North Star CPA",
    values: { engagement_type: "compilation" },
    rows: [
      {
        part: "1",
        key: "accountant_name",
        question: "Accountant or firm",
        answer: "North Star CPA",
      },
      {
        part: "2",
        key: "engagement_type",
        question: "Type of involvement with the financial statements",
        answer: "Compilation engagement (formerly Notice to Reader)",
      },
    ],
    ...values,
  };
}

export function preview(values: Partial<ExportPreview> = {}): ExportPreview {
  return {
    year: { start: "2026-01-01", end: YEAR_END },
    ready: true,
    checks: { no_blockers: true, balance_sheet_balances: true, ties_to_tax_book: true },
    blockers: [],
    schedules: {
      "100": [
        {
          code: "2599",
          description: "Total assets",
          amount: "128300.25",
          total: true,
          accounts: [],
        },
        {
          code: "3499",
          description: "Total liabilities",
          amount: "68499.99",
          total: true,
          accounts: [],
        },
        {
          code: "3640",
          description: "Total liabilities and shareholder equity",
          amount: "128300.25",
          total: true,
          accounts: [],
        },
      ],
      "125": [
        {
          code: "9999",
          description: "Net income/loss after taxes and extraordinary items",
          amount: "29800.26",
          total: true,
          accounts: [],
        },
      ],
    },
    tie_out: [
      {
        key: "assets",
        label: "Total assets (2599)",
        tax_book: "128300.25",
        export: "128300.25",
        difference: "0.00",
      },
      {
        key: "liabilities",
        label: "Total liabilities (3499)",
        tax_book: "68499.99",
        export: "68499.99",
        difference: "0.00",
      },
      {
        key: "equity",
        label: "Shareholder equity incl. the year's earnings (3620)",
        tax_book: "59800.26",
        export: "59800.26",
        difference: "0.00",
      },
      {
        key: "net_income",
        label: "Net income incl. other comprehensive income (3680)",
        tax_book: "29800.26",
        export: "29800.26",
        difference: "0.00",
      },
    ],
    tax_trial_balance: {
      as_of: YEAR_END,
      total_debit: "238500.74",
      total_credit: "238500.74",
      balanced: true,
    },
    schedule_141: schedule141(),
    ...values,
  };
}

export function blockedPreview(): ExportPreview {
  return preview({
    ready: false,
    checks: { no_blockers: false, balance_sheet_balances: false, ties_to_tax_book: true },
    blockers: [
      {
        account: LUNCHES.id,
        code: "6995",
        name: "Meals – team lunches",
        reason: "unmapped",
        gifi: null,
        amount: "40.00",
        detail: "",
      },
    ],
  });
}
