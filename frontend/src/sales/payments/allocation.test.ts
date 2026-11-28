import { allocationState, autoAllocate, cents, planOf } from "./allocation";

/** D-05-T09 — the allocation table's arithmetic: oldest due first, partial cents, the problems. */
const rows = [
  { id: "b", number: "INV-2", date: "2026-05-15", due_date: "2026-06-14", amount_due: "200.00" },
  { id: "a", number: "INV-1", date: "2026-05-01", due_date: "2026-05-31", amount_due: "113.00" },
  { id: "c", number: "INV-3", date: "2026-06-01", due_date: null, amount_due: "0.10" },
];

it("auto-allocates oldest due first until the payment runs out", () => {
  expect(autoAllocate(rows, "150.05")).toEqual({ a: "113.00", b: "37.05", c: "" });
  expect(autoAllocate(rows, "400")).toEqual({ a: "113.00", b: "200.00", c: "0.10" });
  expect(autoAllocate(rows, "")).toEqual({ a: "", b: "", c: "" });
});

it("keeps cents exact and reports what is left, over-invoice and over-payment", () => {
  expect(cents("0.1") + cents("0.2")).toBe(30);
  expect(cents("1,234.56")).toBe(123456);
  const left = allocationState(rows, { a: "113.00", c: "0.10" }, "120");
  expect(left).toMatchObject({ allocated: 11310, unallocated: 690, overPayment: false });
  expect(left.overInvoice).toBeNull();
  expect(allocationState(rows, { a: "113.01" }, "500").overInvoice?.number).toBe("INV-1");
  expect(allocationState(rows, { a: "113", b: "100" }, "200")).toMatchObject({
    unallocated: -1300,
    overPayment: true,
  });
  expect(planOf(rows, { a: "113", b: "", c: "0.1" })).toEqual([
    { invoice: "a", amount: "113.00" },
    { invoice: "c", amount: "0.10" },
  ]);
});
