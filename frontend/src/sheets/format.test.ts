import {
  displayValue,
  editText,
  formatNumberAs,
  isoToSerial,
  parseInput,
  serialToIso,
} from "./format";
import { ErrorValue } from "./engine/values";

/** Spaces in fr-CA numbers are no-break spaces; compare with ordinary ones. */
const plain = (text: string) => text.replace(/[  ]/g, " ");

/** L-01-T08 — number / date / currency formats per locale and typed input. */
describe("sheet formats (L-01-T08)", () => {
  it("1234.5 shows 1,234.50 in en-CA and 1 234,50 in fr-CA", () => {
    expect(formatNumberAs(1234.5, "number", "en-CA")).toBe("1,234.50");
    expect(plain(formatNumberAs(1234.5, "number", "fr-CA"))).toBe("1 234,50");
    expect(formatNumberAs(1234.5, "currency", "en-CA")).toBe("$1,234.50");
    expect(plain(formatNumberAs(1234.5, "currency", "fr-CA"))).toBe("1 234,50 $");
    expect(formatNumberAs(-1234.5, "currency", "en-CA")).toBe("-$1,234.50");
  });

  it("general, percent and date", () => {
    expect(formatNumberAs(1234.5, "general", "en-CA")).toBe("1234.5");
    expect(formatNumberAs(1234.5, "general", "fr-CA")).toBe("1234,5");
    expect(formatNumberAs(0.1 + 0.2, "general", "en-CA")).toBe("0.3");
    expect(formatNumberAs(0.125, "percent", "en-CA")).toBe("12.5%");
    expect(plain(formatNumberAs(0.125, "percent", "fr-CA"))).toBe("12,5 %");
    expect(formatNumberAs(46023, "date", "en-CA")).toBe("1 Jan 2026");
    expect(formatNumberAs(46023, "date", "fr-CA")).toBe("1 janv. 2026");
    expect(serialToIso(46023)).toBe("2026-01-01");
    expect(isoToSerial("2026-12-31")).toBe(46387);
  });

  it("aligns numbers right, text left; errors in words with an error tone", () => {
    expect(displayValue(12, "number", "en-CA")).toEqual({ text: "12.00", align: "end" });
    expect(displayValue("Rent", undefined, "en-CA")).toEqual({ text: "Rent", align: "start" });
    expect(displayValue(new ErrorValue("#DIV/0!"), undefined, "en-CA")).toEqual({
      text: "#DIV/0!",
      align: "center",
      tone: "error",
    });
    expect(displayValue({ error: "#CIRC", path: ["A1", "A1"] }, undefined, "en-CA").text).toBe(
      "#CIRC",
    );
    expect(displayValue(true, undefined, "fr-CA").text).toBe("TRUE");
  });

  it("reads typed input per locale", () => {
    expect(parseInput("1,234.50", "en-CA")).toEqual({ kind: "value", value: 1234.5 });
    expect(parseInput("1 234,50", "fr-CA")).toEqual({ kind: "value", value: 1234.5 });
    expect(parseInput("$1,234.50", "en-CA")).toEqual({
      kind: "value",
      value: 1234.5,
      format: "currency",
    });
    expect(parseInput("(250)", "en-CA")).toEqual({ kind: "value", value: -250 });
    expect(parseInput("12.5%", "en-CA")).toEqual({
      kind: "value",
      value: 0.125,
      format: "percent",
    });
    expect(parseInput("2026-03-31", "en-CA")).toEqual({
      kind: "value",
      value: isoToSerial("2026-03-31"),
      format: "date",
    });
    expect(parseInput("31 mars 2026", "fr-CA", undefined, "2026-12-03")).toMatchObject({
      format: "date",
    });
    expect(parseInput("=SUM(A1:A3)", "en-CA")).toEqual({ kind: "formula", formula: "=SUM(A1:A3)" });
    expect(parseInput("'0123", "en-CA")).toEqual({ kind: "value", value: "0123" });
    expect(parseInput("613-555-1234", "en-CA")).toEqual({ kind: "value", value: "613-555-1234" });
    expect(parseInput("true", "en-CA")).toEqual({ kind: "value", value: true });
    expect(parseInput("12", "en-CA", "currency")).toEqual({
      kind: "value",
      value: 12,
      format: "currency",
    });
    expect(parseInput("", "en-CA")).toEqual({ kind: "empty" });
  });

  it("gives back editable text", () => {
    expect(editText({ f: "=A1*2", v: 4 }, "en-CA")).toBe("=A1*2");
    expect(editText(1234.5, "fr-CA")).toBe("1234,5");
    expect(editText({ v: 46023, z: "date" }, "en-CA")).toBe("2026-01-01");
    expect(editText({ v: 0.125, z: "percent" }, "en-CA")).toBe("12.5%");
    expect(editText("=not a formula", "en-CA")).toBe("'=not a formula");
    expect(editText(undefined, "en-CA")).toBe("");
  });
});
