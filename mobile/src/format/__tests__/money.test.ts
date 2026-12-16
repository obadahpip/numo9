import cases from "@numo9/i18n-format/cases.json";

import { centsToDecimal, formatMoney, isNegativeMoney, isZeroMoney, toCents } from "..";

const nb = (text: string) => text.replace(/ /g, " ");

describe("cents", () => {
  test("decimal strings ↔ integer cents, exactly", () => {
    expect(toCents("1017.00")).toBe(101700);
    expect(toCents("-0.10")).toBe(-10);
    expect(toCents("0.1")).toBe(10);
    expect(toCents("12")).toBe(1200);
    expect(toCents("2.675")).toBe(268); // half away from zero, no float error
    expect(toCents("-2.675")).toBe(-268);
    expect(toCents("-0.001")).toBe(0);
    expect(Object.is(toCents("-0.00"), -0)).toBe(false);
    expect(centsToDecimal(101700)).toBe("1017.00");
    expect(centsToDecimal(-5)).toBe("-0.05");
    expect(centsToDecimal(0)).toBe("0.00");
    expect(centsToDecimal(123456789012345678n)).toBe("1234567890123456.78");
    expect(() => toCents("1,017.00")).toThrow(RangeError);
    expect(() => toCents("abc")).toThrow(RangeError);
    expect(() => centsToDecimal(1.5)).toThrow(RangeError);
  });
});

describe("formatMoney — same output as the web app", () => {
  test.each([
    ["1017.00", "en-CA", "$1,017.00"],
    ["1017.00", "fr-CA", nb("1 017,00 $")],
    ["-1017.00", "en-CA", "-$1,017.00"],
    ["-1017.00", "fr-CA", nb("-1 017,00 $")],
    ["0", "en-CA", "$0.00"],
    ["0.00", "fr-CA", nb("0,00 $")],
    ["-0.001", "en-CA", "$0.00"],
    ["0.5", "en-CA", "$0.50"],
    ["1234567.89", "fr-CA", nb("1 234 567,89 $")],
  ])("%s in %s → %s", (value, locale, expected) => {
    expect(formatMoney(value, locale)).toBe(expected);
  });

  test("integer cents give the same text as decimal strings", () => {
    expect(formatMoney({ cents: 101700 }, "en-CA")).toBe("$1,017.00");
    expect(formatMoney({ cents: -101700 }, "fr-CA")).toBe(nb("-1 017,00 $"));
    expect(formatMoney({ cents: 0 }, "en-CA")).toBe("$0.00");
    expect(formatMoney({ cents: 5n }, "en-CA")).toBe("$0.05");
  });

  test("zero is never a dash or blank", () => {
    for (const locale of ["en-CA", "fr-CA"]) {
      const text = formatMoney("0", locale);
      expect(text).not.toMatch(/—|–/);
      expect(text).toMatch(/0[.,]00/);
    }
  });

  test("accounting, sign and foreign currencies", () => {
    expect(formatMoney("-12", "en-CA", { accounting: true })).toBe("($12.00)");
    expect(formatMoney("5", "en-CA", { sign: "always" })).toBe("+$5.00");
    expect(formatMoney("0", "en-CA", { sign: "always" })).toBe("$0.00");
    expect(formatMoney("-5", "en-CA", { sign: "never" })).toBe("$5.00");
    expect(formatMoney("1017", "en-CA", { currency: "usd" })).toBe(nb("USD 1,017.00"));
    expect(formatMoney("-1017", "fr-CA", { currency: "USD" })).toBe(nb("-1 017,00 USD"));
    expect(formatMoney("1017", "en-CA", { currency: "EUR", accounting: true })).toBe(
      nb("EUR 1,017.00"),
    );
    expect(formatMoney("1017", "en-CA", { currency: "USD", currencyDisplay: "symbol" })).toBe(
      "US$1,017.00",
    );
    expect(formatMoney("1017", "en-CA", { currency: "CAD" })).toBe("$1,017.00");
  });

  test("CAD money cases of the shared fixture (web + backend) match", () => {
    const moneyCases = cases.cases.filter(
      (c) => c.fn === "money" && !(c.options && "currency" in c.options),
    );
    expect(moneyCases.length).toBeGreaterThan(3);
    for (const c of moneyCases) {
      const accounting = Boolean(c.options && (c.options as { accounting?: boolean }).accounting);
      expect(formatMoney(c.value, c.locale, { accounting })).toBe(c.expected);
    }
  });

  test("helpers", () => {
    expect(isNegativeMoney("-0.00")).toBe(false);
    expect(isNegativeMoney({ cents: -1 })).toBe(true);
    expect(isZeroMoney("0.00")).toBe(true);
    expect(isZeroMoney({ cents: 1 })).toBe(false);
  });
});
