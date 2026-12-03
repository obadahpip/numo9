import { SheetDocument } from "./document";
import { copyRange, parseHtmlTable, parseTsv, planPaste } from "./clipboard";

/** L-01-T11 — paste from Excel / Google Sheets (TSV, HTML) and copy. */
describe("clipboard (L-01-T11)", () => {
  it("reads Excel TSV with quoted cells, CRLF and a final line break", () => {
    expect(parseTsv('Rent\t1,200.00\r\n"Line one\nline two"\t"say ""hi"""\r\n')).toEqual([
      ["Rent", "1,200.00"],
      ["Line one\nline two", 'say "hi"'],
    ]);
    expect(parseTsv("a\t\tc")).toEqual([["a", "", "c"]]);
  });

  it("reads a Google Sheets HTML table (colspan → blank cells)", () => {
    const html =
      '<google-sheets-html-origin><table><tbody><tr><td colspan="2">Q1</td><td>Q2</td></tr>' +
      "<tr><td>1&nbsp;200,50</td><td>x</td><td>3</td></tr></tbody></table>";
    expect(parseHtmlTable(html)).toEqual([
      ["Q1", "", "Q2"],
      ["1 200,50", "x", "3"],
    ]);
  });

  it("plans a paste: numbers and dates per locale, formulas, comments kept, clipped at the edge", () => {
    const plan = planPaste(
      { text: "1 234,50\t=A1*2\n2026-03-31\t12,5 %" },
      { row: 0, col: 0 },
      "fr-CA",
      (where) => (where === "B1" ? { v: 1, c: { text: "keep me" } } : undefined),
    );
    expect(plan.cells).toEqual([
      { cell: "A1", value: 1234.5 },
      { cell: "B1", value: { f: "=A1*2", c: { text: "keep me" } } },
      { cell: "A2", value: { v: 46112, z: "date" } },
      { cell: "B2", value: { v: 0.125, z: "percent" } },
    ]);
    const edge = planPaste({ text: "1\t2\t3" }, { row: 9999, col: 198 }, "en-CA");
    expect(edge.cells.map((c) => c.cell)).toEqual(["GQ10000", "GR10000"]);
    expect(edge.clipped).toBe(true);
    expect(
      planPaste(
        { text: "", html: "<table><tr><td>7</td></tr></table>" },
        { row: 2, col: 1 },
        "en-CA",
      ).cells,
    ).toEqual([{ cell: "B3", value: 7 }]);
  });

  it("10,000 cells plan and apply quickly, as one undo step", () => {
    const text = Array.from({ length: 200 }, (_, r) =>
      Array.from({ length: 50 }, (_, c) => (r * 50 + c) / 100).join("\t"),
    ).join("\n");
    const doc = new SheetDocument([{ id: "t1", name: "Sheet1", cells: {} }]);
    const started = performance.now();
    const plan = planPaste({ text }, { row: 0, col: 0 }, "en-CA");
    doc.edit("t1", plan.cells);
    const elapsed = performance.now() - started;
    expect(plan.cells).toHaveLength(10_000);
    expect(doc.cell("t1", "AX200")).toBe(99.99);
    expect(doc.history.size).toBe(1);
    expect(elapsed).toBeLessThan(1000);
  });

  it("copies TSV of the edit text and HTML of the display", () => {
    const doc = new SheetDocument([
      {
        id: "t1",
        name: "Sheet1",
        cells: { A1: "Rent\tdue", B1: { v: 1234.5, z: "number" }, A2: { f: "=B1*2" } },
      },
    ]);
    const copied = copyRange(doc, "t1", { top: 0, left: 0, bottom: 1, right: 1 }, "en-CA");
    expect(copied.text).toBe('"Rent\tdue"\t1234.5\n=B1*2\t');
    expect(copied.html).toBe(
      "<table><tr><td>Rent\tdue</td><td>1,234.50</td></tr><tr><td>2469</td><td></td></tr></table>",
    );
  });
});
