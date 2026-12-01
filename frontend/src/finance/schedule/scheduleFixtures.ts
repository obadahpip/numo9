/**
 * Test fixtures of the FN-02 schedule screens: the car loan's lines from the Python engine
 * (`parity.json`) in the schedule API's shape.
 */
import type { ScheduleLine } from "./api";
import parity from "./parity.json";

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

export function apiLines(id: string): ScheduleLine[] {
  const found = parity.schedules.find((s) => s.id === id);
  if (!found) throw new Error(`no parity schedule ${id}`);
  return (found.lines as ParityLine[]).map((line) => ({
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
  }));
}
