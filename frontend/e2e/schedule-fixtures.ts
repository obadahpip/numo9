/**
 * FN-02 e2e fixtures: the car loan's schedule (35,000 at 6.99 % for 60 months → 692.88) in the
 * shape of the schedule API (`backend/numo9/finance/schedule_api.py`), built from the engine's
 * own lines in `src/finance/schedule/parity.json` (written by the Python engine).
 */
import { readFileSync } from "node:fs";

const parity = JSON.parse(
  readFileSync(new URL("../src/finance/schedule/parity.json", import.meta.url), "utf-8"),
) as {
  schedules: { id: string; lines: ParityLine[] }[];
  whatIf: { id: string; start: Record<string, unknown> }[];
};

export const ORG = "acme";
export const CAR = "44444444-0000-4000-8000-000000000001";

interface ParityLine {
  n: number;
  due: string;
  date: string;
  opening: string;
  payment: string;
  extra: string;
  interest: string;
  principal: string;
  closing: string;
  cumulativeInterest: string;
}

const car = parity.schedules.find((s) => s.id === "car_loan")!;

export function apiLine(line: ParityLine, over: Record<string, unknown> = {}) {
  return {
    n: line.n,
    due: line.due,
    date: line.date,
    opening: line.opening,
    payment: line.payment,
    extra: line.extra,
    interest: line.interest,
    principal: line.principal,
    closing: line.closing,
    cumulative_interest: line.cumulativeInterest,
    status: "scheduled",
    negative_amortisation: false,
    posted_journal: null,
    draws: null,
    repayments: null,
    ...over,
  };
}

export const carLines = car.lines.map((line) =>
  apiLine(
    line,
    line.n === 1
      ? {
          status: "posted",
          posted_journal: {
            id: "66666666-0000-4000-8000-000000000001",
            number: "JE-0412",
            date: "2026-12-01",
            status: "posted",
          },
        }
      : {},
  ),
);

export const carSchedule = {
  loan: { id: CAR, label: "Vehicle loan — RBC Royal Bank", status: "active" },
  currency: "CAD",
  nominal_annual_rate: "6.9900",
  kind: "periodic",
  version: {
    version: 1,
    reason: "Initial schedule",
    active: true,
    created_at: "2026-11-15T10:00:00Z",
    created_by: "Dana Lee",
  },
  versions: 1,
  summary: {
    as_of: "2027-01-15",
    payment: "692.88",
    count: 60,
    final_payment: "692.64",
    payoff_date: "2031-11-01",
    total_interest: "6572.56",
    total_principal: "35000.00",
    total_paid: "41572.56",
    total_cost: "41572.56",
    fiscal_year_start: "2027-01-01",
    interest_ytd_calendar: "201.03",
    interest_ytd_fiscal: "201.03",
    interest_remaining: "6167.65",
    remaining_payments: 58,
    balance: "34019.15",
    next_payment_date: "2027-02-01",
    next_payment: "692.88",
  },
  lines: carLines,
  negative_amortisation: false,
};

/** The what-if answer with no extra: the state the browser projects the slider from. */
export const carWhatIf = {
  extra: "0.00",
  start: parity.whatIf.find((c) => c.id === "car_loan@2027-06-15+0")!.start,
  lines: [],
};
