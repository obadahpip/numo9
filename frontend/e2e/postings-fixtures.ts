/**
 * FN-03 e2e fixtures: the car loan's postings (35,000 at 6.99 % for 60 months → 692.88; payment
 * 1 = 203.88 interest + 489.00 principal) in the shapes of `backend/numo9/finance/posting_api.py`.
 */
export const ORG = "acme";
export const CAR = "44444444-0000-4000-8000-000000000001";
export const STATEMENT_LINE = "77777777-0000-4000-8000-000000000001";

const entry = (n: number, number: number) => ({
  id: `66666666-0000-4000-8000-00000000000${n}`,
  number,
  label: `JE-${String(number).padStart(6, "0")}`,
  date: "2026-12-01",
  status: "posted",
});

const posting = (fields: Record<string, unknown>) => ({
  id: `55555555-0000-4000-8000-${String(Math.random()).slice(2, 14).padEnd(12, "0")}`,
  kind: "payment",
  status: "posted",
  source: "scheduler",
  n: 1,
  version: 1,
  date: "2026-12-01",
  payment: "692.88",
  principal: "489.00",
  interest: "203.88",
  extra: "0.00",
  fee: "0.00",
  variance: "0.00",
  calculated_interest: null,
  period_start: null,
  period_end: null,
  reverse_on: null,
  hold_code: "",
  hold_message: "",
  entry: null,
  reversal: null,
  statement_line: null,
  bank_transaction: null,
  ...fields,
});

const upcoming = [
  [3, "2027-02-01", "198.16", "494.72"],
  [4, "2027-03-01", "195.28", "497.60"],
  [5, "2027-04-01", "192.38", "500.50"],
].map(([n, date, interest, principal]) => ({
  n,
  date,
  payment: "692.88",
  interest,
  principal,
  extra: "0.00",
  closing: "0.00",
  status: "scheduled",
  days_until: 10,
}));

export function carPostings(overrides: Record<string, unknown> = {}) {
  return {
    loan: {
      id: CAR,
      label: "Vehicle loan — RBC Royal Bank",
      status: "active",
      direction: "borrowed",
      is_revolving: false,
      posting_mode: "bank_match",
      overdue_grace_days: 5,
      late_fee_amount: null,
    },
    settings: { accrue_loan_interest: true },
    tieout: {
      ledger: "34511.00",
      schedule: "34511.00",
      difference: "0.00",
      last_posted: 1,
      account: "2701 · Vehicle loan — RBC Royal Bank",
    },
    as_of: "2027-01-12",
    count: 60,
    overdue: [
      posting({
        status: "overdue",
        n: 2,
        date: "2027-01-01",
        interest: "201.03",
        principal: "491.85",
        days_overdue: 11,
      }),
    ],
    held: [],
    upcoming,
    posted: [
      posting({
        kind: "accrual",
        n: 2,
        date: "2026-12-31",
        payment: "194.55",
        interest: "194.55",
        principal: "0.00",
        reverse_on: "2027-01-01",
        entry: entry(2, 431),
      }),
      posting({ entry: entry(1, 412) }),
    ],
    ...overrides,
  };
}

export const statementResult = {
  statement: {
    id: "88888888-0000-4000-8000-000000000001",
    source: "csv",
    file_name: "rbc_vl_0418.csv",
    statement_date: "2027-03-01",
    created_at: "2027-03-05T14:00:00Z",
    reviewed_at: null,
  },
  match: {
    rows: [
      {
        row: 2,
        date: "2026-12-01",
        lender: { payment: "692.88", interest: "203.88", principal: "489.00", balance: "34511.00" },
        schedule: {
          n: 1,
          date: "2026-12-01",
          payment: "692.88",
          interest: "203.88",
          principal: "489.00",
          balance: "34511.00",
        },
        differences: [],
        message: "",
      },
      {
        row: 4,
        date: "2027-02-01",
        lender: { payment: "692.88", interest: "200.41", principal: "492.47", balance: "33526.68" },
        schedule: {
          n: 3,
          date: "2027-02-01",
          payment: "692.88",
          interest: "198.16",
          principal: "494.72",
          balance: "33524.43",
        },
        differences: [
          { figure: "interest", lender: "200.41", schedule: "198.16", difference: "2.25" },
          { figure: "principal", lender: "492.47", schedule: "494.72", difference: "-2.25" },
          { figure: "balance", lender: "33526.68", schedule: "33524.43", difference: "2.25" },
        ],
        message:
          "The lender's statement shows a balance of $33,526.68, but the schedule shows $33,524.43 after the 1 Feb 2027 payment. Review the payment or record a rate change.",
      },
    ],
    differences: 1,
    not_in_schedule: [],
    not_on_statement: [{ n: 2, date: "2027-01-01", payment: "692.88" }],
    summary:
      "The lender's statement shows a balance of $33,526.68, but the schedule shows $33,524.43 after the 1 Feb 2027 payment. Review the payment or record a rate change.",
  },
};
