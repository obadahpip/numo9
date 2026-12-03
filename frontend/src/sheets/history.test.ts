import { History, HISTORY_LIMIT } from "./history";

/** L-01-T10 — undo / redo (100 steps): undo restores value and formula. */
describe("History (L-01-T10)", () => {
  it("undo restores the value and the formula; redo puts the edit back", () => {
    const history = new History();
    history.record({
      tab: "t1",
      changes: [{ cell: "D7", before: { f: "=SUM(D2:D5)", v: 127225.5 }, after: 99 }],
    });
    expect(history.undo()).toEqual({
      tab: "t1",
      cells: [{ cell: "D7", value: { f: "=SUM(D2:D5)", v: 127225.5 } }],
    });
    expect(history.canUndo).toBe(false);
    expect(history.redo()).toEqual({ tab: "t1", cells: [{ cell: "D7", value: 99 }] });
    expect(history.redo()).toBeNull();
  });

  it("keeps the last 100 steps", () => {
    const history = new History();
    for (let i = 1; i <= 150; i += 1) {
      history.record({ tab: "t1", changes: [{ cell: "A1", before: i - 1, after: i }] });
    }
    expect(history.size).toBe(HISTORY_LIMIT);
    let last = null;
    let steps = 0;
    while (history.canUndo) {
      last = history.undo();
      steps += 1;
    }
    expect(steps).toBe(100);
    expect(last).toEqual({ tab: "t1", cells: [{ cell: "A1", value: 50 }] });
  });

  it("a new edit clears redo; an edit that changes nothing isn't recorded", () => {
    const history = new History();
    history.record({ tab: "t1", changes: [{ cell: "A1", before: undefined, after: "x" }] });
    history.undo();
    expect(history.canRedo).toBe(true);
    history.record({ tab: "t1", changes: [{ cell: "B1", before: undefined, after: 1 }] });
    expect(history.canRedo).toBe(false);
    history.record({ tab: "t1", changes: [{ cell: "B1", before: 1, after: 1 }] });
    expect(history.size).toBe(1);
  });

  it("a range edit (paste, clear) is one step", () => {
    const history = new History();
    history.record({
      tab: "t2",
      changes: [
        { cell: "A1", before: 1, after: undefined },
        { cell: "A2", before: { f: "=A1*2" }, after: undefined },
      ],
    });
    expect(history.undo()?.cells).toEqual([
      { cell: "A1", value: 1 },
      { cell: "A2", value: { f: "=A1*2" } },
    ]);
  });
});
