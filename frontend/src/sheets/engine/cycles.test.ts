/**
 * L-01-T05 — circular references in the browser engine: #CIRC with the cell path (the shared
 * vectors pin the paths); a 10,000-cell ring resolves fast and never hangs.
 */
import { ErrorValue, recalculate, type Cells } from "./index";

describe("circular references (L-01-T05)", () => {
  it("names the cell path: A1 → B1 → A1", () => {
    const values = recalculate({ Sheet1: { A1: { f: "=B1" }, B1: { f: "=A1" }, C1: 5 } });
    const a1 = values.get("Sheet1!A1");
    expect(a1).toBeInstanceOf(ErrorValue);
    expect((a1 as ErrorValue).code).toBe("#CIRC");
    expect((a1 as ErrorValue).path).toEqual(["A1", "B1", "A1"]);
  });

  it("a 10,000-cell ring resolves in well under a second, paths cut after 10 steps", () => {
    const ring: Cells = {};
    for (let i = 1; i <= 10_000; i += 1) ring[`A${i}`] = { f: `=A${(i % 10_000) + 1}` };
    const started = performance.now();
    const values = recalculate({ Sheet1: ring });
    const elapsed = performance.now() - started;
    const last = values.get("Sheet1!A10000") as ErrorValue;
    expect(last.path).toEqual([
      "A10000",
      "A1",
      "A2",
      "A3",
      "A4",
      "A5",
      "A6",
      "A7",
      "A8",
      "A9",
      "A10",
      "…",
      "A10000",
    ]);
    expect(elapsed).toBeLessThan(1000);
  });
});
