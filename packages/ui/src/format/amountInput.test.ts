/**
 * Amount input parser (X-01-T08): `1 234,56`, `1234,56`, `1,234.56`, `1234.56` in both locales;
 * `1,234` in fr-CA is ambiguous (hint, never a silent ×1000).
 */
import { parseAmount } from "./parse";
import type { AppLocale } from "./locale";

type Row = [input: string, locale: AppLocale, digits: number, value: string | null];

const NB = " ";

// 40 parse cases: [input, locale, fraction digits, expected value (null = not accepted)].
const CASES: Row[] = [
  // the four forms of the card, in both locales
  ["1 234,56", "fr-CA", 2, "1234.56"],
  ["1234,56", "fr-CA", 2, "1234.56"],
  ["1,234.56", "fr-CA", 2, "1234.56"],
  ["1234.56", "fr-CA", 2, "1234.56"],
  ["1 234,56", "en-CA", 2, "1234.56"],
  ["1234,56", "en-CA", 2, "1234.56"],
  ["1,234.56", "en-CA", 2, "1234.56"],
  ["1234.56", "en-CA", 2, "1234.56"],
  // spaces of every kind as thousands separators (Excel paste, Intl output)
  [`1${NB}234,56`, "fr-CA", 2, "1234.56"],
  ["1 234,56", "fr-CA", 2, "1234.56"],
  [`1${NB}234${NB}567,89${NB}$`, "fr-CA", 2, "1234567.89"],
  ["1.234,56", "fr-CA", 2, "1234.56"],
  ["1.234.567,89", "en-CA", 2, "1234567.89"],
  ["1,234,567.89", "fr-CA", 2, "1234567.89"],
  // currency marks and signs
  ["$1,234.56", "en-CA", 2, "1234.56"],
  ["1 234,56 $", "fr-CA", 2, "1234.56"],
  ["-1 234,56", "fr-CA", 2, "-1234.56"],
  ["(1,234.56)", "en-CA", 2, "-1234.56"],
  ["−12,5", "fr-CA", 2, "-12.50"],
  ["12,5", "fr-CA", 2, "12.50"],
  ["12.5", "fr-CA", 2, "12.50"],
  ["0,05", "fr-CA", 2, "0.05"],
  ["1234", "fr-CA", 2, "1234.00"],
  // one separator + three digits: the rule
  ["1,234", "en-CA", 2, "1234.00"], // en-CA groups with ","
  ["12,345", "en-CA", 2, "12345.00"],
  ["1,234", "fr-CA", 2, null], // ambiguous in a French money field
  ["1.234", "fr-CA", 2, null], // ambiguous
  ["1.234", "en-CA", 2, null], // ambiguous (European grouping or 3 decimals)
  ["-1,234", "fr-CA", 2, null],
  ["1 234 $", "fr-CA", 2, "1234.00"], // a space is never ambiguous
  ["1,234", "fr-CA", 4, "1.2340"], // unit price: the French decimal mark
  ["1.234", "en-CA", 4, "1.2340"], // unit price: the English decimal mark
  ["1.234", "fr-CA", 4, null], // still ambiguous: "." isn't the French mark
  ["1,234", "en-CA", 4, "1234.0000"],
  // not amounts
  ["", "fr-CA", 2, null],
  ["abc", "en-CA", 2, null],
  ["1,2,3", "en-CA", 2, null],
  ["12,345,6", "en-CA", 2, null],
  ["1.234,567", "fr-CA", 2, null], // too many decimals for money
  ["--12", "fr-CA", 2, null], // two signs
];

describe("parseAmount — 40 cases", () => {
  it("has 40 cases", () => expect(CASES).toHaveLength(40));

  it.each(CASES)("%j in %s (%i decimals) → %s", (input, locale, digits, expected) => {
    expect(parseAmount(input, { locale, fractionDigits: digits }).value).toBe(expected);
  });
});

describe("ambiguity", () => {
  it("1,234 in fr-CA is never read as 1234 silently: both readings for the hint", () => {
    expect(parseAmount("1,234", { locale: "fr-CA" })).toEqual({
      value: null,
      ambiguous: { thousands: "1234.00", decimal: null },
    });
    expect(parseAmount("1,234", { locale: "fr-CA", fractionDigits: 3 }).value).toBe("1.234");
    expect(parseAmount("1.234", { locale: "fr-CA", fractionDigits: 3 }).ambiguous).toEqual({
      thousands: "1234.000",
      decimal: "1.234",
    });
    expect(parseAmount("(1.234)", { locale: "en-CA" }).ambiguous?.thousands).toBe("-1234.00");
  });

  it("unambiguous input has no hint", () => {
    expect(parseAmount("1 234,56", { locale: "fr-CA" }).ambiguous).toBeNull();
    expect(parseAmount("abc", { locale: "fr-CA" })).toEqual({ value: null, ambiguous: null });
  });
});

// Property test: any amount printed by Intl in either locale (or typed in the other convention)
// reads back to the same value, and the parse never multiplies or divides by 1000.
function* amounts(seed: number, count: number): Generator<string> {
  let state = seed;
  const next = () => {
    state = (state * 1103515245 + 12345) % 2 ** 31;
    return state;
  };
  for (let i = 0; i < count; i += 1) {
    const whole = next() % 10 ** (1 + (next() % 9));
    const cents = next() % 100;
    const sign = next() % 5 === 0 ? "-" : "";
    yield `${sign}${whole}.${String(cents).padStart(2, "0")}`;
  }
}

describe("property: format → parse round trip", () => {
  const values = [...amounts(20261207, 500)];

  it.each(["en-CA", "fr-CA"] as const)("Intl output in %s reads back exactly", (locale) => {
    const format = new Intl.NumberFormat(locale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    for (const value of values) {
      const text = format.format(value as unknown as number);
      const expected = /[1-9]/.test(value) ? value : value.replace("-", "");
      expect(parseAmount(text, { locale }).value).toBe(expected);
    }
  });

  it("a French user's input in English convention reads back exactly (and vice versa)", () => {
    const en = new Intl.NumberFormat("en-CA", { minimumFractionDigits: 2 });
    const fr = new Intl.NumberFormat("fr-CA", { minimumFractionDigits: 2 });
    for (const value of values) {
      const expected = /[1-9]/.test(value) ? value : value.replace("-", "");
      expect(parseAmount(en.format(value as unknown as number), { locale: "fr-CA" }).value).toBe(
        expected,
      );
      expect(parseAmount(fr.format(value as unknown as number), { locale: "en-CA" }).value).toBe(
        expected,
      );
    }
  });
});
