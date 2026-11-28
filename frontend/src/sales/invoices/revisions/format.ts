import type { AppLocale } from "@numo9/ui";

const formats = new Map<string, Intl.NumberFormat>();

/** A delta as the revision screens show it: `−113.00`, `+13.00`, `0.00` (a true minus sign). */
export function signedAmount(value: string, locale: AppLocale): string {
  const tag = locale === "fr-CA" ? "fr-CA" : "en-CA";
  let format = formats.get(tag);
  if (!format) {
    format = new Intl.NumberFormat(tag, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
      signDisplay: "exceptZero",
    });
    formats.set(tag, format);
  }
  return format.format(value as unknown as number).replace("-", "−");
}

/** An amount without a currency sign: `1,017.00` / `1 017,00`. */
export function plainAmount(value: string, locale: AppLocale): string {
  return signedAmount(value, locale).replace(/^[+−]/, (sign) => (sign === "+" ? "" : sign));
}
