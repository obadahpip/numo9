import { describe, expect, it } from "vitest";

import type { MaxBuildable } from "./assemblyApi";
import {
  addMoney,
  availability,
  divideCost,
  gridProblems,
  grossQty,
  indicatorState,
  lessThan,
  multiplyMoney,
  validQty,
  validScrap,
} from "./assemblyMath";

const max = (quantity: string | null): MaxBuildable => ({
  bom: "b",
  location: { id: "main", code: "MAIN", name: "Main Warehouse" },
  quantity,
  limiting: null,
  components: [],
});

describe("assembly math (H-08-T08, T09)", () => {
  it("gross quantity = qty × (1 + scrap %), six decimals", () => {
    expect(grossQty("0.25", "2")).toBe("0.255");
    expect(grossQty("1", "5")).toBe("1.05");
    expect(grossQty("4", "")).toBe("4");
    expect(grossQty("0.333333", "33.33")).toBe("0.444433");
    expect(grossQty("x", "1")).toBeNull();
  });

  it("money: labour per unit × quantity, sums and cost per unit", () => {
    expect(multiplyMoney("25", "5")).toBe("125.00");
    expect(multiplyMoney("12.345", "3")).toBe("37.04");
    expect(addMoney("2251.56", "125")).toBe("2376.56");
    expect(divideCost("2376.56", "5")).toBe("475.312");
    expect(divideCost("10", "3")).toBe("3.333333");
    expect(divideCost("1", "0")).toBeNull();
    expect(lessThan("6", "10")).toBe(true);
    expect(lessThan("10", "6")).toBe(false);
  });

  it("validation of a draft's grid", () => {
    expect(validQty("0.000001")).toBe(true);
    expect(validQty("0")).toBe(false);
    expect(validQty("1.0000001")).toBe(false);
    expect(validScrap("")).toBe(true);
    expect(validScrap("99.99")).toBe(true);
    expect(validScrap("100")).toBe(false);
    expect(
      gridProblems([
        { key: "a", component: "tb", qty: "1", scrap: "" },
        { key: "b", component: "tb", qty: "0", scrap: "100" },
        { key: "c", component: null, qty: "1", scrap: "" },
      ]),
    ).toEqual([
      { kind: "duplicate", line: 2, component: "tb" },
      { kind: "qty", line: 2 },
      { kind: "scrap", line: 2 },
      { kind: "missing", line: 3 },
    ]);
  });

  it("indicator states: enough, fewer, none, no limit, no bill", () => {
    expect(indicatorState(max("6"), "5")).toBe("enough");
    expect(indicatorState(max("6"), "6")).toBe("enough");
    expect(indicatorState(max("6"), "10")).toBe("fewer");
    expect(indicatorState(max("0"), "1")).toBe("none");
    expect(indicatorState(max(null), "1")).toBe("unlimited");
    expect(indicatorState(null, "1")).toBe("noBill");
  });

  it("availability on a build: OK, short (blocks), back-order (doesn't)", () => {
    expect(availability("20", "26", false)).toEqual({ state: "ok", missing: "0" });
    expect(availability("10", "9", false)).toEqual({ state: "short", missing: "1" });
    expect(availability("5.25", "3", true)).toEqual({ state: "backorder", missing: "2.25" });
    expect(availability("1.275", "-2", true)).toEqual({ state: "backorder", missing: "1.275" });
  });
});
