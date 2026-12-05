/**
 * L-02-T04 — the ledger functions are server-only in the browser engine: a GL cell keeps the
 * value the server stored (`v`) and formulas using it compute from that value.
 */
import { isServerFunction } from "./functions";
import { functionDoc } from "./catalogue";
import { keyOf, recalculate, toJson } from "./index";

describe("ledger functions in the browser engine (L-02-T04)", () => {
  it("never evaluates them: the stored server value stands", () => {
    const values = recalculate({
      Sheet1: {
        A1: { f: '=GL("5000","2026-01-01","2026-12-31","tax")', v: 2400 },
        A2: { f: '=GLBAL("1000","2026-12-31")', v: { error: "#NOACCESS" } },
        A3: { f: "=A1*2" },
        A4: { f: '=TB("*",46387)' },
      },
    });
    expect(toJson(values.get(keyOf("Sheet1", "A1"))!)).toBe(2400);
    expect(toJson(values.get(keyOf("Sheet1", "A2"))!)).toEqual({ error: "#NOACCESS" });
    expect(toJson(values.get(keyOf("Sheet1", "A3"))!)).toBe(4800);
    expect(toJson(values.get(keyOf("Sheet1", "A4"))!)).toBe(0); // not computed yet: blank → 0
  });

  it("registers and documents the five functions", () => {
    for (const name of ["GL", "GLBAL", "TB", "GLTAX", "ASSETNBV"]) {
      expect(isServerFunction(name)).toBe(true);
      expect(functionDoc(name)).toBeDefined();
    }
    expect(isServerFunction("SUM")).toBe(false);
  });
});
