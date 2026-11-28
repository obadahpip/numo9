/**
 * The allocation table's arithmetic (D-05-T09), in cents so 0.1 + 0.2 never shows up: the
 * auto-allocate plan (oldest due first, each invoice taking what it owes until the payment runs
 * out — the server's `auto_allocate`, D-05-T02), the running unallocated amount and the problems
 * flagged before anything is sent (an amount above what an invoice owes, a total above the
 * payment). What is left over is kept as a customer credit (D-05-T04).
 */
export interface Owing {
  id: string;
  number: string;
  date: string;
  due_date: string | null;
  amount_due: string;
}

export const cents = (value: string): number => {
  const parsed = Number(String(value || "0").replace(/[\s,$]/g, ""));
  return Number.isFinite(parsed) ? Math.round(parsed * 100) : 0;
};

export const money = (amount: number): string => (amount / 100).toFixed(2);

/** Oldest due first: due date, then invoice date (no due date sorts last), then the given order. */
export function oldestDueFirst<T extends Owing>(rows: readonly T[]): T[] {
  return rows
    .map((row, index) => ({ row, index }))
    .sort(
      (a, b) =>
        (a.row.due_date ?? "9999-12-31").localeCompare(b.row.due_date ?? "9999-12-31") ||
        a.row.date.localeCompare(b.row.date) ||
        a.index - b.index,
    )
    .map(({ row }) => row);
}

/** The auto-allocate plan for `amount`: invoice id → amount ("" for those it doesn't reach). */
export function autoAllocate(rows: readonly Owing[], amount: string): Record<string, string> {
  let left = Math.max(0, cents(amount));
  const plan: Record<string, string> = {};
  for (const row of oldestDueFirst(rows)) {
    const take = Math.min(left, cents(row.amount_due));
    plan[row.id] = take > 0 ? money(take) : "";
    left -= take;
  }
  return plan;
}

export interface AllocationState {
  /** Σ allocated, in cents. */
  allocated: number;
  /** Payment − allocated, in cents (negative when over-allocated). */
  unallocated: number;
  /** The first invoice given more than it owes. */
  overInvoice: Owing | null;
  /** The allocations add up to more than the payment. */
  overPayment: boolean;
}

export function allocationState(
  rows: readonly Owing[],
  amounts: Record<string, string>,
  amount: string,
): AllocationState {
  const allocated = rows.reduce((sum, row) => sum + Math.max(0, cents(amounts[row.id] ?? "")), 0);
  const unallocated = cents(amount) - allocated;
  return {
    allocated,
    unallocated,
    overInvoice: rows.find((row) => cents(amounts[row.id] ?? "") > cents(row.amount_due)) ?? null,
    overPayment: unallocated < 0,
  };
}

/** The plan sent to the API: every invoice with an amount above zero, in table order. */
export function planOf(
  rows: readonly Owing[],
  amounts: Record<string, string>,
): { invoice: string; amount: string }[] {
  return rows
    .filter((row) => cents(amounts[row.id] ?? "") > 0)
    .map((row) => ({ invoice: row.id, amount: money(cents(amounts[row.id] ?? "")) }));
}
