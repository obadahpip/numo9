/**
 * Money display (Y-01-T11) on @numo9/i18n-format — the same output as the web app and the PDFs:
 * "$1,017.00" / "1 017,00 $" (U+00A0), "-$12.00", zero "$0.00" (never "—" or blank).
 *
 * Input is either the API's decimal string ("1017.00") or integer cents (`{ cents: 101700 }`).
 * Foreign currencies show their ISO code by default ("USD 1,017.00" / "1 017,00 USD") so a US
 * amount is never mistaken for Canadian dollars; `currencyDisplay: "symbol"` gives the web's
 * "US$1,017.00".
 */
import { formatLocale, money } from "@numo9/i18n-format";

import { centsToDecimal, type Cents } from "./cents";

export type MoneyValue = string | { cents: Cents };

export const HOME_CURRENCY = "CAD";

export interface FormatMoneyOptions {
  /** ISO 4217; default CAD. */
  currency?: string;
  /** Negative amounts in parentheses, as on statements: "($12.00)". */
  accounting?: boolean;
  /** "auto" (default): minus for negatives; "always": "+$5.00" for positives too; "never": absolute value. */
  sign?: "auto" | "always" | "never";
  /** Foreign currencies: "code" (default) or "symbol" (web style "US$"). CAD is always "$". */
  currencyDisplay?: "code" | "symbol";
}

/** The decimal string of a money value. */
export function moneyDecimal(value: MoneyValue): string {
  return typeof value === "string" ? value.trim() : centsToDecimal(value.cents);
}

export function isNegativeMoney(value: MoneyValue): boolean {
  const text = moneyDecimal(value);
  return text.startsWith("-") && /[1-9]/.test(text);
}

export function isZeroMoney(value: MoneyValue): boolean {
  return !/[1-9]/.test(moneyDecimal(value));
}

export function isForeignCurrency(currency: string | null | undefined): boolean {
  return !!currency && currency.toUpperCase() !== HOME_CURRENCY;
}

const NBSP = " ";
const codeFormats = new Map<string, Intl.NumberFormat>();

function moneyWithCode(
  value: string,
  locale: string,
  currency: string,
  accounting: boolean,
): string {
  const tag = formatLocale(locale);
  const key = `${tag}|${currency}|${accounting}`;
  let format = codeFormats.get(key);
  if (!format) {
    format = new Intl.NumberFormat(tag, {
      style: "currency",
      currency,
      currencyDisplay: "code",
      currencySign: accounting ? "accounting" : "standard",
      roundingMode: "halfExpand",
    } as Intl.NumberFormatOptions);
    codeFormats.set(key, format);
  }
  let text = format.format(value as unknown as number);
  if (value.startsWith("-") && !/[1-9]/.test(text.replace(/[^\d]/g, ""))) {
    text = format.format(value.slice(1) as unknown as number);
  }
  // Same spacing rules as @numo9/i18n-format: U+00A0 between digits and around the code.
  return text.replace(/[  ]/g, NBSP);
}

/** "$1,017.00" / "1 017,00 $"; see FormatMoneyOptions. */
export function formatMoney(
  value: MoneyValue,
  locale: string,
  {
    currency = HOME_CURRENCY,
    accounting = false,
    sign = "auto",
    currencyDisplay = "code",
  }: FormatMoneyOptions = {},
): string {
  let decimal = moneyDecimal(value);
  const code = currency.toUpperCase();
  if (sign === "never" && decimal.startsWith("-")) decimal = decimal.slice(1);
  const text =
    isForeignCurrency(code) && currencyDisplay === "code"
      ? moneyWithCode(decimal, locale, code, accounting)
      : money(decimal, locale, { currency: code, accounting });
  if (sign === "always" && !decimal.startsWith("-") && /[1-9]/.test(decimal)) return `+${text}`;
  return text;
}
