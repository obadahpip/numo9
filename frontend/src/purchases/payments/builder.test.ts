import { describe, expect, it } from "vitest";

import type { CandidateBill } from "./api";
import { amountProblem, defaultAmount, filterBills, matchesChip, totals } from "./builder";

const TODAY = "2026-06-20";

function bill(id: string, over: Partial<CandidateBill> = {}): CandidateBill {
  return {
    id,
    number: `BILL-${id}`,
    supplier_invoice_no: `INV-${id}`,
    supplier: { id: "s1", name: "Cedar Supply Co." },
    date: "2026-06-01",
    due_date: "2026-07-01",
    total: "100.00",
    amount_due: "100.00",
    excluded: null,
    discount: null,
    url: "",
    ...over,
  };
}

describe("batch builder rules (E-06-T12)", () => {
  it("filter chips: due within 7 days, overdue, discount ends soon", () => {
    const overdue = bill("1", { due_date: "2026-06-10" });
    const soon = bill("2", { due_date: "2026-06-27" });
    const later = bill("3", { due_date: "2026-07-20" });
    const discount = bill("4", {
      discount: { amount: "2.00", pct: "2.00", until: "2026-06-22", days_left: 2 },
    });
    expect(matchesChip(overdue, "due7", TODAY)).toBe(true);
    expect(matchesChip(soon, "due7", TODAY)).toBe(true);
    expect(matchesChip(later, "due7", TODAY)).toBe(false);
    expect(matchesChip(overdue, "overdue", TODAY)).toBe(true);
    expect(matchesChip(soon, "overdue", TODAY)).toBe(false);
    expect(matchesChip(discount, "discount", TODAY)).toBe(true);
    expect(matchesChip(later, "discount", TODAY)).toBe(false);
    const all = [overdue, soon, later, discount];
    expect(filterBills(all, new Set(["due7"]), "", TODAY).map((b) => b.id)).toEqual(["1", "2"]);
    expect(filterBills(all, new Set(), "inv-3", TODAY).map((b) => b.id)).toEqual(["3"]);
  });

  it("pays what is owed less the open discount, and totals the batch", () => {
    const plain = bill("1", { amount_due: "250.00" });
    const discounted = bill("2", {
      amount_due: "113.00",
      supplier: { id: "s2", name: "Maple" },
      discount: { amount: "2.26", pct: "2.00", until: "2026-06-25", days_left: 5 },
    });
    expect(defaultAmount(plain)).toBe("250.00");
    expect(defaultAmount(discounted)).toBe("110.74");
    const chosen = new Map([
      ["1", { amount: "250.00", discount: "0.00" }],
      ["2", { amount: "110.74", discount: "2.26" }],
    ]);
    expect(totals([plain, discounted], chosen)).toEqual({
      count: 2,
      amount: "360.74",
      discount: "2.26",
      settles: "363.00",
      suppliers: 2,
    });
    expect(amountProblem(plain, { amount: "250.01", discount: "0" })).toBe("over");
    expect(amountProblem(plain, { amount: "0", discount: "0" })).toBe("positive");
    expect(amountProblem(discounted, { amount: "110.74", discount: "2.26" })).toBeNull();
  });
});
