// Y-02-T11 / F-07: what the server said when a spend would take a bank or cash account below zero
// (numo9.ledger.journals_api._refused):
//
//   422 ledger.journal.override_reason_required — the policy WARNS (e.g. an adviser, or chequing):
//       the same request goes through with `override_reason` (the reason is recorded and shown);
//   409 ledger.journal.negative_cash            — the policy BLOCKS it for this person (e.g. petty
//       cash for anyone who isn't an adviser): no reason unblocks it — choose another account,
//       or record the money that funded it first.
//
// Both carry `shortfalls` (account, lowest balance and when, the server's message) and `adviser`.
// The app never decides itself — it shows what the server answered.
import { ApiError } from "@/api";
import { toCents } from "@/format";

import type { Shortfall } from "./types";

export const WARN_CODE = "ledger.journal.override_reason_required";
export const BLOCK_CODE = "ledger.journal.negative_cash";

export interface NegativeCash {
  kind: "warn" | "block";
  adviser: boolean;
  detail: string;
  shortfalls: Shortfall[];
  reference: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** The F-07 refusal in an API error, or null for any other error. */
export function negativeCashOf(error: unknown): NegativeCash | null {
  if (!(error instanceof ApiError)) return null;
  const kind =
    error.status === 422 && error.code === WARN_CODE
      ? "warn"
      : error.status === 409 && error.code === BLOCK_CODE
        ? "block"
        : null;
  if (!kind) return null;
  const body = isRecord(error.body) ? error.body : {};
  const shortfalls = Array.isArray(body.shortfalls)
    ? body.shortfalls.filter(isRecord).map((s) => s as unknown as Shortfall)
    : [];
  return {
    kind,
    adviser: body.adviser === true,
    detail: error.message,
    shortfalls,
    reference: error.reference,
  };
}

/**
 * Preview at entry (before anything is sent): the balance the account would have after this
 * spend, when it goes below zero — integer cents, so "−994.17" is exact. Liabilities (cards,
 * lines of credit) are never checked, as on the server. Null when it stays at or above zero.
 */
export function projectedNegative(
  balance: string | null | undefined,
  amountCents: number | null,
  { isLiability, kind }: { isLiability: boolean; kind: "spend" | "receive" },
): number | null {
  if (kind !== "spend" || isLiability || balance == null || !amountCents) return null;
  const after = toCents(balance) - amountCents;
  return after < 0 ? after : null;
}
