import { vi } from "vitest";

import { SheetDocument } from "./document";
import { ErrorValue } from "./engine/values";

/** L-01-T10 (and the workspace's document) — edits, undo / redo through the document. */
describe("SheetDocument", () => {
  const doc = () =>
    new SheetDocument([
      { id: "t1", name: "Lead schedule", cells: { A1: 10, A2: 20, A3: { f: "=SUM(A1:A2)" } } },
      { id: "t2", name: "Rates", cells: { A1: 0.13 } },
    ]);

  it("undo restores value and formula; redo re-applies; both reach autosave", () => {
    const sheet = doc();
    const changes: { cells: string[]; local: boolean }[] = [];
    sheet.subscribe((c) => changes.push(c));
    expect(sheet.value("t1", "A3")).toBe(30);
    sheet.edit("t1", [{ cell: "A3", value: 99 }]);
    expect(sheet.cell("t1", "A3")).toBe(99);
    expect(sheet.undo()).toEqual({
      tab: "t1",
      cells: [{ cell: "A3", value: { f: "=SUM(A1:A2)" } }],
    });
    expect(sheet.cell("t1", "A3")).toEqual({ f: "=SUM(A1:A2)" });
    expect(sheet.value("t1", "A3")).toBe(30);
    sheet.redo();
    expect(sheet.cell("t1", "A3")).toBe(99);
    expect(changes.map((c) => [c.cells, c.local])).toEqual([
      [["A3"], true],
      [["A3"], true],
      [["A3"], true],
    ]);
  });

  it("recalculates across tabs; a merge from others is no undo step", () => {
    const sheet = doc();
    sheet.edit("t1", [{ cell: "B1", value: { f: "=A1*Rates!A1" } }]);
    expect(sheet.value("t1", "B1")).toBeCloseTo(1.3, 10);
    sheet.merge("t2", { A1: 0.05 });
    expect(sheet.value("t1", "B1")).toBe(0.5);
    expect(sheet.history.size).toBe(1);
    sheet.edit("t1", [{ cell: "B2", value: { f: "=B2" } }]);
    expect((sheet.value("t1", "B2") as ErrorValue).code).toBe("#CIRC");
  });

  it("a range edit is one undo step; unchanged cells are not reported", () => {
    const sheet = doc();
    const listener = vi.fn();
    sheet.subscribe(listener);
    sheet.edit("t1", [
      { cell: "A1", value: undefined },
      { cell: "A2", value: undefined },
      { cell: "C1", value: undefined },
    ]);
    expect(listener).toHaveBeenCalledWith({ tab: "t1", cells: ["A1", "A2"], local: true });
    sheet.undo();
    expect([sheet.cell("t1", "A1"), sheet.cell("t1", "A2")]).toEqual([10, 20]);
  });
});
