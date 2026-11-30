/**
 * TypeScript port of the loan schedule engine (FN-02-T13) for the instant what-if preview.
 *
 * Same conventions as `backend/numo9/finance/schedule` (ADR-0010): periodic rate
 * `(1 + j/m)^(m/p) − 1` held to 28 significant digits; blended payment `(P − B·v^n)·i / (1 − v^n)`
 * rounded half-up to the cent; per line `interest = opening × i` half-up, `principal = payment −
 * interest`, the last payment `opening + interest`; an extra payment goes to principal and a
 * payment above what is owed pays the loan off. Exact `bigint` arithmetic — no floats — so the
 * lines are the Python engine's character for character; `parity.json` (written by
 * `backend/tests/loan_parity.py`) is checked by `engine.test.ts`.
 *
 * - `generate(terms)` — the full schedule of a periodic loan (no events);
 * - `projectFrom(start, extra)` — the rest of a schedule from the server's continuation state with
 *   `extra` paid with every payment (the slider); `whatIf(start, extra)` compares it with no extra.
 */
import {
  type Ratio,
  ZERO,
  add,
  centsToRatio,
  compare,
  div,
  divHalfUp,
  formatCents,
  isZero,
  nthRoot,
  parseCents,
  parseDecimal,
  powInt,
  ratio,
  roundSignificant,
  sub,
} from "./decimal";

export type Compounding = "monthly" | "semi_annual" | "annual" | "daily" | "simple";
export type PaymentFrequency =
  "weekly" | "bi_weekly" | "semi_monthly" | "monthly" | "quarterly" | "annual";
export type PaymentType = "blended" | "fixed_principal" | "interest_only" | "custom";

const COMPOUNDING_PER_YEAR: Record<Compounding, number | null> = {
  monthly: 12,
  semi_annual: 2,
  annual: 1,
  daily: 365,
  simple: null,
};
const PAYMENTS_PER_YEAR: Record<PaymentFrequency, number> = {
  weekly: 52,
  bi_weekly: 26,
  semi_monthly: 24,
  monthly: 12,
  quarterly: 4,
  annual: 1,
};

export interface Terms {
  principal: string;
  nominalRate: string; // a fraction: "0.0699"
  payments: number;
  firstPaymentDate: string; // ISO date
  compounding: Compounding;
  paymentFrequency: PaymentFrequency;
  paymentType: PaymentType;
  balloon: string;
  businessDayRoll: boolean;
  holidays: string[];
  paymentAmount?: string; // custom payment loans
}

export interface Line {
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

export interface PaymentDate {
  n: number;
  due: string;
  date: string;
}

/** The server's state of a schedule at its next payment (`schedule.Continuation`). */
export interface Continuation {
  n: number;
  balance: string;
  cumulativeInterest: string;
  periodicRate: string;
  regular: string;
  paymentType: PaymentType;
  payments: number;
  dates: PaymentDate[];
  exact: boolean;
}

// ---- rates -------------------------------------------------------------------------------------

/** Effective rate per payment period, 28 significant digits (Python `rates.periodic_rate`). */
export function periodicRate(
  nominal: string,
  compounding: Compounding,
  frequency: PaymentFrequency,
): Ratio {
  const j = parseDecimal(nominal);
  if (isZero(j)) return ZERO;
  const p = PAYMENTS_PER_YEAR[frequency];
  const m = COMPOUNDING_PER_YEAR[compounding];
  if (m === null) return roundSignificant(div(j, ratio(BigInt(p))));
  if (m === p) return roundSignificant(div(j, ratio(BigInt(m))));
  const base = add(ratio(1n), div(j, ratio(BigInt(m))));
  if (m % p === 0) return roundSignificant(sub(powInt(base, m / p), ratio(1n)));
  return roundSignificant(sub(nthRoot(powInt(base, m), p), ratio(1n)));
}

// ---- dates -------------------------------------------------------------------------------------

function parseDate(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y!, m! - 1, d!));
}

function iso(date: Date): string {
  return date.toISOString().slice(0, 10);
}

function monthEnd(year: number, monthIndex: number): number {
  return new Date(Date.UTC(year, monthIndex + 1, 0)).getUTCDate();
}

function addDays(date: Date, days: number): Date {
  return new Date(date.getTime() + days * 86_400_000);
}

/** The payment dates of a loan (Python `dates.payment_dates`). */
export function paymentDates(
  first: string,
  frequency: PaymentFrequency,
  count: number,
  businessDayRoll = false,
  holidays: readonly string[] = [],
): PaymentDate[] {
  const start = parseDate(first);
  const due: Date[] = [];
  if (frequency === "weekly" || frequency === "bi_weekly") {
    const step = frequency === "weekly" ? 7 : 14;
    for (let k = 0; k < count; k++) due.push(addDays(start, step * k));
  } else if (frequency === "semi_monthly") {
    let year = start.getUTCFullYear();
    let month = start.getUTCMonth();
    const last = monthEnd(year, month);
    if (start.getUTCDate() !== 15 && start.getUTCDate() !== last) {
      throw new RangeError("Semi-monthly payments fall on the 15th and the last day of the month.");
    }
    let half = start.getUTCDate() === 15 ? 0 : 1;
    while (due.length < count) {
      due.push(new Date(Date.UTC(year, month, half === 0 ? 15 : monthEnd(year, month))));
      half ^= 1;
      if (half === 0) {
        month += 1;
        if (month === 12) [year, month] = [year + 1, 0];
      }
    }
  } else {
    const step = frequency === "monthly" ? 1 : frequency === "quarterly" ? 3 : 12;
    const day = start.getUTCDate();
    for (let k = 0; k < count; k++) {
      const months = start.getUTCMonth() + step * k;
      const year = start.getUTCFullYear() + Math.floor(months / 12);
      const month = months % 12;
      due.push(new Date(Date.UTC(year, month, Math.min(day, monthEnd(year, month)))));
    }
  }
  const closed = new Set(holidays);
  return due.map((when, index) => {
    let paid = when;
    while (
      businessDayRoll &&
      (paid.getUTCDay() === 0 || paid.getUTCDay() === 6 || closed.has(iso(paid)))
    ) {
      paid = addDays(paid, 1);
    }
    return { n: index + 1, due: iso(when), date: iso(paid) };
  });
}

// ---- payments ----------------------------------------------------------------------------------

/** Level payment in cents (Python `blended_payment`): exact, then half-up to the cent. */
export function blendedPayment(
  principal: bigint,
  rate: Ratio,
  payments: number,
  balloon = 0n,
): bigint {
  if (payments < 1) throw new RangeError("A loan needs at least one payment.");
  if (isZero(rate)) return divHalfUp(principal - balloon, BigInt(payments));
  // with 1 + i = a/b: payment = (P·aⁿ − B·bⁿ)·(a − b) / (b·(aⁿ − bⁿ))
  const a = rate.den + rate.num;
  const b = rate.den;
  const n = BigInt(payments);
  const an = a ** n;
  const bn = b ** n;
  return divHalfUp((principal * an - balloon * bn) * (a - b), b * (an - bn));
}

/** Fixed-principal instalment in cents: `(P − B)/n` half-up. */
export function principalInstalment(principal: bigint, payments: number, balloon = 0n): bigint {
  return divHalfUp(principal - balloon, BigInt(payments));
}

function interestFor(balance: bigint, rate: Ratio): bigint {
  return divHalfUp(balance * rate.num, rate.den);
}

function regularPayment(
  type: PaymentType,
  balance: bigint,
  rate: Ratio,
  remaining: number,
  balloon: bigint,
  paymentAmount: bigint | null,
): bigint {
  const b = balloon < balance ? balloon : balance > 0n ? balance : 0n;
  if (type === "blended") return blendedPayment(balance, rate, remaining, b);
  if (type === "custom") {
    if (paymentAmount === null) throw new RangeError("A custom payment loan needs its payment.");
    return paymentAmount;
  }
  if (type === "fixed_principal") return principalInstalment(balance, remaining, b);
  return 0n;
}

function linePayment(type: PaymentType, regular: bigint, interest: bigint): bigint {
  if (type === "fixed_principal") return regular + interest;
  if (type === "interest_only") return interest;
  return regular;
}

interface LoopInput {
  type: PaymentType;
  rate: Ratio;
  regular: bigint;
  total: number;
  balance: bigint;
  cumulative: bigint;
  dates: readonly PaymentDate[];
  extra: bigint;
}

function run(input: LoopInput): Line[] {
  const lines: Line[] = [];
  let { balance, cumulative } = input;
  for (const when of input.dates) {
    const interest = interestFor(balance, input.rate);
    let paid = linePayment(input.type, input.regular, interest);
    let extra = input.extra;
    if (when.n === input.total || balance + interest <= paid + extra) {
      paid = balance + interest;
      extra = 0n;
    }
    const principal = paid + extra - interest;
    cumulative += interest;
    lines.push({
      n: when.n,
      due: when.due,
      date: when.date,
      opening: formatCents(balance),
      payment: formatCents(paid + extra),
      extra: formatCents(extra),
      interest: formatCents(interest),
      principal: formatCents(principal),
      closing: formatCents(balance - principal),
      cumulativeInterest: formatCents(cumulative),
    });
    balance -= principal;
    if (balance === 0n) break;
  }
  return lines;
}

export interface Generated {
  periodicRate: Ratio;
  payment: string;
  lines: Line[];
}

/** Every line of a periodic loan without events (Python `generate_schedule`). */
export function generate(terms: Terms): Generated {
  const rate = periodicRate(terms.nominalRate, terms.compounding, terms.paymentFrequency);
  const principal = parseCents(terms.principal);
  const balloon = parseCents(terms.balloon);
  const amount = terms.paymentAmount ? parseCents(terms.paymentAmount) : null;
  const regular = regularPayment(
    terms.paymentType,
    principal,
    rate,
    terms.payments,
    balloon,
    amount,
  );
  if (terms.paymentType === "blended" && regular <= interestFor(principal, rate)) {
    throw new RangeError("The payment doesn't cover the first period's interest.");
  }
  const dates = paymentDates(
    terms.firstPaymentDate,
    terms.paymentFrequency,
    terms.payments,
    terms.businessDayRoll,
    terms.holidays,
  );
  const lines = run({
    type: terms.paymentType,
    rate,
    regular,
    total: terms.payments,
    balance: principal,
    cumulative: 0n,
    dates,
    extra: 0n,
  });
  const level = terms.paymentType === "blended" || terms.paymentType === "custom";
  return { periodicRate: rate, payment: level ? formatCents(regular) : lines[0]!.payment, lines };
}

/** The rest of a schedule from the server's continuation with `extra` paid with every payment. */
export function projectFrom(start: Continuation, extra: string): Line[] {
  const amount = parseCents(extra || "0");
  return run({
    type: start.paymentType,
    rate: parseDecimal(start.periodicRate),
    regular: parseCents(start.regular),
    total: start.payments,
    balance: parseCents(start.balance),
    cumulative: parseCents(start.cumulativeInterest),
    dates: start.dates,
    extra: amount > 0n ? amount : 0n,
  });
}

export interface WhatIfResult {
  lines: Line[];
  totalInterest: string;
  interestSaved: string;
  payoffDate: string | null;
  payoffDateBefore: string | null;
  paymentsSaved: number;
}

function totalInterest(lines: readonly Line[]): bigint {
  return lines.reduce((sum, line) => sum + parseCents(line.interest), 0n);
}

/** The slider's figures: the rest of the schedule with `extra`, against no extra. */
export function whatIf(start: Continuation, extra: string): WhatIfResult {
  const base = projectFrom(start, "0");
  const lines = projectFrom(start, extra);
  const before = totalInterest(base);
  const after = totalInterest(lines);
  return {
    lines,
    totalInterest: formatCents(after),
    interestSaved: formatCents(before - after),
    payoffDate: lines.at(-1)?.date ?? null,
    payoffDateBefore: base.at(-1)?.date ?? null,
    paymentsSaved: base.length - lines.length,
  };
}

/** A ratio as a decimal string with up to `places` decimals (for display and tests). */
export function ratioText(value: Ratio, places = 40): string {
  const scaled = divHalfUp(value.num * 10n ** BigInt(places), value.den);
  const sign = scaled < 0n ? "-" : "";
  const digits = (scaled < 0n ? -scaled : scaled).toString().padStart(places + 1, "0");
  const text = `${digits.slice(0, -places)}.${digits.slice(-places)}`.replace(/\.?0+$/, "");
  return `${sign}${text}`;
}

export { centsToRatio, compare };
