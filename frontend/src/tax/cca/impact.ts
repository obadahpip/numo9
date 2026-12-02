/**
 * The impact panel's arithmetic on the client (I-03-T20/T21), the same rules as the server's
 * `numo9.assets.cca_claims.impact_of` / `optimal_claims`, so the panel follows every keystroke
 * without a round trip: NI after = NI before CCA − Σ claims; the loss of the year =
 * max(0, −NI); a claim **creates** a loss when the year had none and **increases** it otherwise;
 * the carry-forward is the loss after the claim. Exact decimal strings (no floating point).
 */
import { compareDecimals, subtractDecimals, sumDecimals } from "@numo9/ui";

import type { CcaRow, LossEffect } from "./api";

export interface LiveImpact {
  niBefore: string;
  claim: string;
  maxCca: string;
  niAfter: string;
  lossBefore: string;
  lossAfter: string;
  lossCreated: string;
  lossIncreased: string;
  carryForward: string;
  unclaimed: string;
  effect: LossEffect;
}

const ZERO = "0.00";

function max(a: string, b: string): string {
  return compareDecimals(a, b) >= 0 ? a : b;
}

function min(a: string, b: string): string {
  return compareDecimals(a, b) <= 0 ? a : b;
}

/** max(0, −value). */
export function lossOf(netIncome: string): string {
  return max(ZERO, subtractDecimals(ZERO, netIncome));
}

/** The claim of each row: the typed value when it reads as an amount, else the saved claim. */
export function claimOf(row: CcaRow, claims: Record<string, string | null>): string {
  return claims[row.class_no] ?? row.claim;
}

export function liveImpact(
  niBefore: string,
  rows: readonly CcaRow[],
  claims: Record<string, string | null>,
): LiveImpact {
  const claim = sumDecimals(rows.map((row) => claimOf(row, claims)));
  const maxCca = sumDecimals(rows.map((row) => row.max_cca));
  const niAfter = subtractDecimals(niBefore, claim);
  const lossBefore = lossOf(niBefore);
  const lossAfter = lossOf(niAfter);
  const hadLoss = compareDecimals(lossBefore, ZERO) > 0;
  const lossCreated = hadLoss ? ZERO : lossAfter;
  const lossIncreased = hadLoss ? subtractDecimals(lossAfter, lossBefore) : ZERO;
  const effect: LossEffect =
    compareDecimals(lossCreated, ZERO) > 0
      ? "creates"
      : compareDecimals(lossIncreased, ZERO) > 0
        ? "increases"
        : "none";
  return {
    niBefore,
    claim,
    maxCca,
    niAfter,
    lossBefore,
    lossAfter,
    lossCreated,
    lossIncreased,
    carryForward: lossAfter,
    unclaimed: subtractDecimals(maxCca, claim),
    effect,
  };
}

/** Claims that bring NI for tax to 0, class by class in grid order (server: optimal_claims). */
export function optimalClaims(niBefore: string, rows: readonly CcaRow[]): Record<string, string> {
  let left = max(ZERO, niBefore);
  const claims: Record<string, string> = {};
  for (const row of rows) {
    const claim = min(row.max_cca, left);
    claims[row.class_no] = claim;
    left = subtractDecimals(left, claim);
  }
  return claims;
}

/** One row's "Optimal" button: what the other rows' current claims leave, up to its maximum. */
export function optimalForRow(
  niBefore: string,
  rows: readonly CcaRow[],
  classNo: string,
  claims: Record<string, string | null>,
): string {
  const others = sumDecimals(
    rows.filter((row) => row.class_no !== classNo).map((row) => claimOf(row, claims)),
  );
  const target = rows.find((row) => row.class_no === classNo);
  if (!target) return ZERO;
  return min(target.max_cca, max(ZERO, subtractDecimals(niBefore, others)));
}

/** Within 0 … the row's maximum CCA. */
export function claimInRange(row: CcaRow, claim: string): boolean {
  return compareDecimals(claim, ZERO) >= 0 && compareDecimals(claim, row.max_cca) <= 0;
}
