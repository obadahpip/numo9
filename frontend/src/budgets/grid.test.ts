import { addRows, applyAmounts, gridTotals, toLines, toRows } from "./grid";
import { grid } from "./fixtures";

/** K-04-T06 — the budget grid ⇄ LineGrid lines: totals, fill previews, added rows. */
describe("budget grid lines", () => {
  it("round-trips the server grid and totals the net", () => {
    const lines = toLines(grid());
    expect(lines.map((l) => l.id)).toEqual(["4000|", "5100|", "6100|RENO-24"]);
    expect(toRows(lines, 12)[0]).toEqual({
      account: "4000",
      project: null,
      amounts: Array(12).fill("10000.00"),
    });
    expect(toRows(lines, 12)[2]?.project).toBe("RENO-24");
    const totals = gridTotals(lines, 12);
    expect(totals.net[0]).toBe("9000.00");
    expect(totals.netTotal).toBe("108000.00");
  });

  it("applies a fill preview to its rows only and recomputes the row total", () => {
    const lines = toLines(grid());
    const next = applyAmounts(
      lines,
      [{ account: "6100", project: "RENO-24", amounts: Array(12).fill("1000.00") }],
      12,
    );
    expect(next[2]?.total).toBe("12000.00");
    expect(next[0]).toBe(lines[0]);
  });

  it("adds new rows once, revenue first, by code", () => {
    const lines = toLines(grid());
    const row = { accountType: "expense" as const, project: "", projectLabel: "" };
    const next = addRows(
      lines,
      [
        { ...row, account: "6200", accountLabel: "6200 · Advertising" },
        { ...row, account: "5100", accountLabel: "5100 · Job materials" },
        { ...row, account: "4100", accountLabel: "4100 · Services", accountType: "revenue" },
      ],
      12,
    );
    expect(next.map((l) => l.id)).toEqual(["4000|", "4100|", "5100|", "6100|RENO-24", "6200|"]);
    expect(next.find((l) => l.id === "6200|")?.m11).toBe("0.00");
  });
});
