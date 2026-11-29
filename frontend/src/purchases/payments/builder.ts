/**
 * Batch builder rules (E-06-T12): the filter chips, the amount each chosen bill is paid and the
 * totals bar.
 *
 * - **Due ≤ 7 days** — due within the next 7 days or already overdue;
 * - **Overdue** — the due date has passed;
 * - **Discount ends soon** — an early-payment discount is still open and ends within 3 days;
 * - the search box matches the supplier, the bill number or the supplier's invoice number.
 *
 * A chosen bill is paid what it owes less the early-payment discount still open (E-07): the
 * payment **settles** the amount paid plus the discount. Bills of suppliers that can't be paid by
 * EFT (no bank details) can't be chosen for an EFT batch.
 */
import type { CandidateBill } from "./api";

export type Chip = "due7" | "overdue" | "discount";
export const CHIPS: readonly Chip[] = ["due7", "overdue", "discount"];
export const DISCOUNT_SOON_DAYS = 3;

const DAY = 86_400_000;

export function daysUntil(date: string | null, today: string): number | null {
  if (!date) return null;
  return Math.round((Date.parse(date) - Date.parse(today)) / DAY);
}

export function matchesChip(bill: CandidateBill, chip: Chip, today: string): boolean {
  const due = daysUntil(bill.due_date, today);
  if (chip === "overdue") return due !== null && due < 0;
  if (chip === "due7") return due !== null && due <= 7;
  return bill.discount !== null && bill.discount.days_left <= DISCOUNT_SOON_DAYS;
}

export function filterBills(
  bills: readonly CandidateBill[],
  chips: ReadonlySet<Chip>,
  text: string,
  today: string,
): CandidateBill[] {
  const query = text.trim().toLowerCase();
  return bills.filter(
    (bill) =>
      [...chips].every((chip) => matchesChip(bill, chip, today)) &&
      (!query ||
        [bill.supplier.name, bill.number, bill.supplier_invoice_no].some((v) =>
          v.toLowerCase().includes(query),
        )),
  );
}

const cents = (value: string) => Math.round(Number(value || "0") * 100);
const money = (value: number) => (value / 100).toFixed(2);

/** The discount a full payment of the bill takes (what is still open), in dollars. */
export function discountOf(bill: CandidateBill): string {
  if (!bill.discount) return "0.00";
  return money(Math.min(cents(bill.discount.amount), cents(bill.amount_due)));
}

/** What the bill is paid by default: the amount due less the open discount. */
export function defaultAmount(bill: CandidateBill): string {
  return money(cents(bill.amount_due) - cents(discountOf(bill)));
}

export interface Totals {
  count: number;
  amount: string;
  discount: string;
  settles: string;
  suppliers: number;
}

export function totals(
  bills: readonly CandidateBill[],
  chosen: ReadonlyMap<string, { amount: string; discount: string }>,
): Totals {
  let amount = 0;
  let discount = 0;
  const suppliers = new Set<string>();
  for (const bill of bills) {
    const row = chosen.get(bill.id);
    if (!row) continue;
    amount += cents(row.amount);
    discount += cents(row.discount);
    suppliers.add(bill.supplier.id);
  }
  return {
    count: chosen.size,
    amount: money(amount),
    discount: money(discount),
    settles: money(amount + discount),
    suppliers: suppliers.size,
  };
}

/** A payment the server will refuse: nothing paid, or more settled than the bill owes. */
export function amountProblem(
  bill: CandidateBill,
  row: { amount: string; discount: string },
): "positive" | "over" | null {
  const paid = cents(row.amount);
  if (!Number.isFinite(paid) || paid <= 0) return "positive";
  if (paid + cents(row.discount) > cents(bill.amount_due)) return "over";
  return null;
}
