/**
 * FN-02-T13 — the TypeScript port of the schedule engine gives the Python engine's lines character
 * for character on every fixture (`parity.json`, written by backend/tests/loan_parity.py from the
 * Python engine; pytest checks the file matches the engine).
 */
import { describe, expect, it } from "vitest";

import {
  compare,
  divHalfUp,
  formatCents,
  nthRoot,
  parseDecimal,
  ratio,
  roundSignificant,
} from "./decimal";
import {
  type Continuation,
  type Line,
  type Terms,
  blendedPayment,
  generate,
  paymentDates,
  periodicRate,
  projectFrom,
  ratioText,
  whatIf,
} from "./engine";
import parity from "./parity.json";

interface ScheduleCase {
  id: string;
  terms: Omit<Terms, "compounding" | "paymentFrequency" | "paymentType"> & {
    compounding: string;
    paymentFrequency: string;
    paymentType: string;
  };
  periodicRate: string;
  payment: string;
  lines: Line[];
}

interface WhatIfCase {
  id: string;
  start: Omit<Continuation, "paymentType"> & { paymentType: string };
  extra: string;
  lines: Line[];
}

const schedules = parity.schedules as ScheduleCase[];
const cases = parity.whatIf as WhatIfCase[];

describe("parity with the Python engine", () => {
  it.each(schedules.map((c) => [c.id, c] as const))("full schedule: %s", (_id, data) => {
    const result = generate(data.terms as Terms);
    expect(compare(result.periodicRate, parseDecimal(data.periodicRate))).toBe(0);
    expect(result.payment).toBe(data.payment);
    expect(result.lines).toEqual(data.lines);
  });

  it.each(cases.map((c) => [c.id, c] as const))("what-if: %s", (_id, data) => {
    const start = data.start as Continuation;
    expect(start.exact).toBe(true);
    expect(projectFrom(start, data.extra)).toEqual(data.lines);
  });

  it("covers the fixtures and the extra amounts", () => {
    expect(schedules).toHaveLength(9);
    expect(cases.length).toBeGreaterThanOrEqual(20);
    expect(cases.some((c) => c.lines.length === 1)).toBe(true); // an extra that pays off at once
  });
});

describe("engine details", () => {
  it("car loan anchor: 692.88 × 59 then 692.64", () => {
    const car = schedules.find((c) => c.id === "car_loan")!;
    const lines = generate(car.terms as Terms).lines;
    expect(lines.slice(0, 59).every((l) => l.payment === "692.88")).toBe(true);
    expect(lines[59]!.payment).toBe("692.64");
    expect(lines[0]!.interest).toBe("203.88"); // 203.875 exactly: half-up
    expect(blendedPayment(3_500_000n, periodicRate("0.0699", "monthly", "monthly"), 60)).toBe(
      69_288n,
    );
  });

  it("semi-annual mortgage rate to 28 significant digits", () => {
    const rate = periodicRate("0.0479", "semi_annual", "monthly");
    expect(ratioText(rate)).toBe("0.003952406455044746326861574681");
    expect(ratioText(periodicRate("0.0745", "daily", "monthly"))).toBe(
      "0.006227007529397016393267924725",
    );
  });

  it("rounds half-up (cents) and half-even (28 digits) like Python", () => {
    expect(divHalfUp(5n, 2n)).toBe(3n);
    expect(divHalfUp(-5n, 2n)).toBe(-3n);
    expect(formatCents(-5n)).toBe("-0.05");
    expect(formatCents(0n)).toBe("0.00");
    expect(ratioText(roundSignificant(ratio(1n, 3n), 5))).toBe("0.33333");
    expect(ratioText(roundSignificant(parseDecimal("0.000125"), 2))).toBe("0.00012"); // tie → even
    expect(ratioText(roundSignificant(parseDecimal("0.000135"), 2))).toBe("0.00014");
    expect(ratioText(nthRoot(ratio(2n), 2, 10))).toBe("1.4142135623");
  });

  it("month-end and semi-monthly dates", () => {
    expect(paymentDates("2027-01-31", "monthly", 3).map((d) => d.due)).toEqual([
      "2027-01-31",
      "2027-02-28",
      "2027-03-31",
    ]);
    expect(paymentDates("2027-01-15", "semi_monthly", 4).map((d) => d.due)).toEqual([
      "2027-01-15",
      "2027-01-31",
      "2027-02-15",
      "2027-02-28",
    ]);
    expect(paymentDates("2027-01-30", "monthly", 1, true)[0]!.date).toBe("2027-02-01");
    expect(() => paymentDates("2027-01-10", "semi_monthly", 2)).toThrow(/15th/);
  });

  it("what-if figures: interest saved and the new payoff date", () => {
    const zero = cases.find((c) => c.id === "car_loan@2027-06-15+0")!;
    const result = whatIf(zero.start as Continuation, "692.88");
    const server = cases.find((c) => c.id === "car_loan@2027-06-15+692.88")!;
    expect(result.lines).toEqual(server.lines);
    expect(result.payoffDate).toBe("2029-07-01");
    expect(result.payoffDateBefore).toBe("2031-11-01");
    expect(result.paymentsSaved).toBe(53 - 25);
    expect(Number(result.interestSaved)).toBeGreaterThan(0);
    expect(whatIf(zero.start as Continuation, "0").interestSaved).toBe("0.00");
  });
});
