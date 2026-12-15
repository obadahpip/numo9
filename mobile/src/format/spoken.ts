/**
 * Accessible spoken money (Y-01-T11): the accessibilityLabel of every amount, so screen readers
 * say "one thousand seventeen dollars" instead of "dollar one comma zero one seven point zero zero".
 *
 *   spokenMoney("1017.00", "en-CA")  → "one thousand seventeen dollars"
 *   spokenMoney("-12.50", "fr-CA")   → "moins douze dollars et cinquante cents"
 */
import type { MobileLocale } from "@/i18n";

import { toCents } from "./cents";
import { message } from "./messages";
import { HOME_CURRENCY, moneyDecimal, type MoneyValue } from "./money";
import { numberWords } from "./numberWords";

const SPOKEN_CURRENCIES = new Set(["CAD", "USD", "EUR", "GBP"]);

export function spokenMoney(
  value: MoneyValue,
  locale: MobileLocale,
  {
    currency = HOME_CURRENCY,
    sign = "auto",
  }: { currency?: string; sign?: "auto" | "always" | "never" } = {},
): string {
  const cents = BigInt(toCents(moneyDecimal(value)));
  const negative = cents < 0n;
  const abs = negative ? -cents : cents;
  const whole = abs / 100n;
  const fraction = Number(abs % 100n);
  const code = currency.toUpperCase();
  const known = SPOKEN_CURRENCIES.has(code) ? code : "other";
  // French: "un million de dollars" — "de" after a round million/milliard.
  const de = locale === "fr-CA" && whole >= 1_000_000n && whole % 1_000_000n === 0n;
  const count = whole > 1_000_000n ? 1_000_000 : Number(whole);
  let text = message(locale, "mobileUi.spokenMoney.whole", {
    words: numberWords(whole, locale) + (de ? " de" : ""),
    count,
    currency: known,
    code,
  });
  if (fraction) {
    const centsText = message(locale, "mobileUi.spokenMoney.cents", {
      words: numberWords(fraction, locale),
      count: fraction,
      currency: known,
    });
    text = message(locale, "mobileUi.spokenMoney.join", { whole: text, cents: centsText });
  }
  if (negative && sign !== "never") {
    return message(locale, "mobileUi.spokenMoney.negative", { amount: text });
  }
  if (!negative && abs > 0n && sign === "always") {
    return message(locale, "mobileUi.spokenMoney.positive", { amount: text });
  }
  return text;
}
