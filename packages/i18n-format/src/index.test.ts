import cases from "../i18n_format_cases.json";
import { dateTime, formatLocale, money, percent, runCase, time, type FormatCase } from "./index";

const NB = "\u00a0";

describe("shared fixture with the backend (i18n_format_cases.json)", () => {
  it.each((cases.cases as FormatCase[]).map((c) => [c.fn, c.value, c.locale, c] as const))(
    "%s(%s) in %s",
    (_fn, _value, _locale, entry) => {
      expect(runCase(entry)).toBe(entry.expected);
    },
  );

  it("covers every function in both locales", () => {
    const seen = new Set((cases.cases as FormatCase[]).map((c) => `${c.fn}|${c.locale}`));
    for (const fn of ["money", "decimal", "percent", "date", "time", "dateTime"])
      for (const locale of ["en-CA", "fr-CA"]) expect(seen.has(`${fn}|${locale}`)).toBe(true);
  });
});

describe("formatters", () => {
  it("prints the acceptance formats", () => {
    expect(money("1234.56", "fr-CA")).toBe(`1${NB}234,56${NB}$`);
    expect(time("16:33", "fr-CA")).toBe("16 h 33");
    expect(time("16:33", "en-CA")).toBe("4:33 p.m.");
  });

  it("never prints a narrow no-break space", () => {
    const outputs = [
      money("-1234.56", "fr-CA", { accounting: true }),
      percent("0.5", "fr-CA"),
      dateTime("2026-11-07T21:33:00Z", "en-CA"),
    ];
    for (const text of outputs) expect(text).not.toContain("\u202f");
  });

  it("formats exactly from decimal strings (no binary floating point)", () => {
    expect(money("0.1", "en-CA")).toBe("$0.10");
    expect(money("12345678901234.565", "en-CA")).toBe("$12,345,678,901,234.57");
  });

  it("maps any language tag to a supported locale", () => {
    expect(formatLocale("fr_CA")).toBe("fr-CA");
    expect(formatLocale("fr")).toBe("fr-CA");
    expect(formatLocale("en-XA")).toBe("en-CA");
    expect(formatLocale(undefined)).toBe("en-CA");
  });

  it("rejects input that is not a decimal, a date or a clock time", () => {
    expect(() => money("1,234.56", "en-CA")).toThrow(RangeError);
    expect(() => time("4pm", "en-CA")).toThrow(RangeError);
  });
});
