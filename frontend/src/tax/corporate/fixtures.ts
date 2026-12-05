/**
 * Corporate tax fixtures for component tests and Playwright (G-08-T15 … T17): the T2 fixture of
 * G-08-T18 — a CCPC in Ontario, tax year 2026: accounting NI 180,000.00; Schedule 1 additions
 * amortization 12,000.00 and meals 1,500.00, deduction CCA 15,000.00 → NI for tax 178,500.00; a
 * 2024 loss of 8,500.00 applied → taxable income 170,000.00; federal 15,300.00; Ontario 4,583.01
 * (3.2 % to 30 June, 2.2 % from 1 July); total 19,883.01; paid 18,000.00; owing 1,883.01.
 */
import type { Computation, Diff, Preview, Steps, Version } from "./api";

export const ORG = "7f3c2a10-1b2c-4d5e-8f90-a1b2c3d4e5f6";
export const YEAR = 2026;

const rate = (jurisdiction: string, type: string, percent: string, limit: string | null) => ({
  jurisdiction,
  rate_type: type,
  percent,
  business_limit: limit,
  segments: [{ rate: percent, start: "2026-01-01", end: "2026-12-31", days: 365, rate_id: 1 }],
});

export function steps(): Steps {
  const onSmall = rate("ON", "small_business", "2.6959", "500000.00");
  onSmall.segments = [
    { rate: "3.2000", start: "2026-01-01", end: "2026-06-30", days: 181, rate_id: 20 },
    { rate: "2.2000", start: "2026-07-01", end: "2026-12-31", days: 184, rate_id: 21 },
  ];
  return {
    year: { start: "2026-01-01", end: "2026-12-31", days: 365, is_short: false },
    income: {
      accounting_net_income: "180000.00",
      additions: [
        {
          key: "amortization",
          label: "Amortization add-back",
          schedule1_line: "104",
          kind: "addition",
          amount: "12000.00",
          source: "schedule1",
          journals: [
            {
              entry: "j-amort",
              number: 7,
              date: "2026-12-31",
              narration: "Book amortization",
              amount: "12000.00",
            },
          ],
        },
        {
          key: "meals_entertainment",
          label: "Meals and entertainment (50 %)",
          schedule1_line: "121",
          kind: "addition",
          amount: "1500.00",
          source: "schedule1",
          journals: [],
        },
      ],
      deductions: [
        {
          key: "cca",
          label: "Capital cost allowance",
          schedule1_line: "403",
          kind: "deduction",
          amount: "15000.00",
          source: "schedule1",
          journals: [],
        },
      ],
      total_additions: "13500.00",
      total_deductions: "15000.00",
      net_income_for_tax: "178500.00",
    },
    loss: {
      available: [{ loss_year: 2024, remaining: "8500.00", last_year: 2044 }],
      expired: [],
      total_available: "8500.00",
      requested: null,
      maximum: "8500.00",
      applied: "8500.00",
      allocation: [{ loss_year: 2024, amount: "8500.00" }],
      loss_created: "0.00",
      taxable_income: "170000.00",
    },
    federal: {
      ccpc: true,
      terms: { share: "100.00", reduction: "0.00", days: 365, is_short: false, fraction: "1" },
      base_limit: "500000.00",
      business_limit: "500000.00",
      small_business: {
        income: "170000.00",
        rate: "9",
        tax: "15300.00",
        rate_detail: rate("CA", "small_business", "9", "500000.00"),
      },
      general: {
        income: "0.00",
        rate: "15",
        tax: "0.00",
        rate_detail: rate("CA", "general", "15", null),
      },
      total: "15300.00",
    },
    provincial: {
      provinces: [
        {
          province: "ON",
          percent: "100.00",
          allocated_income: "170000.00",
          business_limit: "500000.00",
          small_business: {
            income: "170000.00",
            rate: "2.6959",
            tax: "4583.01",
            rate_detail: onSmall,
          },
          general: {
            income: "0.00",
            rate: "11.5",
            tax: "0.00",
            rate_detail: rate("ON", "general", "11.5", null),
          },
          total: "4583.01",
        },
      ],
      total: "4583.01",
    },
    balance: {
      federal: "15300.00",
      provincial: "4583.01",
      total_tax: "19883.01",
      payments: [
        { paid_on: "2026-03-31", amount: "4500.00", reference: "Q1", source: "manual" },
        { paid_on: "2026-06-30", amount: "4500.00", reference: "Q2", source: "manual" },
        { paid_on: "2026-09-30", amount: "4500.00", reference: "Q3", source: "manual" },
        { paid_on: "2026-12-31", amount: "4500.00", reference: "Q4", source: "manual" },
      ],
      paid: "18000.00",
      balance: "1883.01",
      position: "owing",
      due_date: "2027-03-31",
      due_months: 3,
    },
    instalments: {
      required: true,
      frequency: "quarterly",
      basis: "19883.01",
      threshold: "3000.00",
      schedule: [
        { due_date: "2027-03-31", amount: "4970.75" },
        { due_date: "2027-06-30", amount: "4970.75" },
        { due_date: "2027-09-30", amount: "4970.75" },
        { due_date: "2027-12-31", amount: "4970.76" },
      ],
      total: "19883.01",
    },
    warnings: [],
  };
}

export function version(values: Partial<Version> = {}): Version {
  return {
    number: 1,
    status: "draft",
    status_label: "Draft",
    computed_at: "2026-12-04T15:00:00Z",
    computed_by: { name: "A. Nguyen" },
    confirmed_at: null,
    confirmed_by: null,
    provision_journal: null,
    provision_amount: "0.00",
    totals: {
      net_income_for_tax: "178500.00",
      taxable_income: "170000.00",
      federal_tax: "15300.00",
      provincial_tax: "4583.01",
      total_tax: "19883.01",
      paid: "18000.00",
      balance: "1883.01",
      loss_created: "0.00",
    },
    steps: steps(),
    inputs: {
      profile: {
        ccpc: true,
        business_limit_share: "100.00",
        business_limit_reduction: "0.00",
        associated_group_note: "",
        allocations: [{ province: "ON", percent: "100.00" }],
      },
      loss_to_apply: null,
    },
    ...values,
  };
}

export function preview(values: Partial<Preview> = {}): Preview {
  return {
    version: 1,
    date: "2026-12-31",
    journal_type: "adjusting",
    book: "accounting",
    total_tax: "19883.01",
    previous_total: "0.00",
    amount: "19883.01",
    lines: [
      {
        account: { id: "a-7000", code: "7000", name: "Income taxes – current" },
        category: "income_tax_expense",
        book: "accounting",
        debit: "19883.01",
        credit: "0.00",
      },
      {
        account: { id: "a-2150", code: "2150", name: "Income taxes payable" },
        category: null,
        book: "accounting",
        debit: "0.00",
        credit: "19883.01",
      },
    ],
    posts_nothing: false,
    accounts_missing: false,
    ...values,
  };
}

export function diff(values: Partial<Diff> = {}): Diff {
  return {
    from: null,
    to: 1,
    changes: [],
    inputs: [],
    ...values,
  };
}

export const DISCLAIMER = {
  version: "2026-12-1",
  title: "About this computation",
  body: "Numo9 is accounting software; it does not give tax advice. Until an accountant confirms it, it is an estimate for accountant review.",
  rates: "Rates are data with their source and effective dates (client to confirm).",
  not_included: "Not included: refundable taxes, credits, minimum taxes.",
};

export function computation(values: Partial<Computation> = {}): Computation {
  return {
    disclaimer: DISCLAIMER,
    tax_year: YEAR,
    computed: true,
    year: { start: "2026-01-01", end: "2026-12-31" },
    loss_to_apply: null,
    stale: false,
    stale_reasons: [],
    checked_at: "2026-12-04T15:00:00Z",
    label: "estimate",
    version: version(),
    confirmed: null,
    changes_since_confirmed: diff(),
    provision_preview: preview(),
    ...values,
  };
}

export function confirmed(): Computation {
  const done = version({
    status: "confirmed",
    status_label: "Confirmed",
    confirmed_at: "2026-12-05T10:00:00Z",
    confirmed_by: { name: "L. Tremblay" },
    provision_journal: { id: "j-prov", number: 42 },
    provision_amount: "19883.01",
  });
  return computation({
    label: "confirmed",
    version: done,
    confirmed: { ...done, steps: undefined, inputs: undefined },
    changes_since_confirmed: null,
    provision_preview: null,
  });
}

export function stale(): Computation {
  return computation({ stale: true, stale_reasons: ["ledger", "cca"] });
}

export const EMPTY: Computation = {
  tax_year: YEAR,
  computed: false,
  version: null,
  label: "estimate",
};
