/** Money and date formats of the pay-run screens (the locale's, CAD). */
export function formatMoney(locale: string, value: string): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(
    Number(value),
  );
}

/** `2026-12-11` → "December 11, 2026" (calendar dates: no time zone shift). */
export function formatDay(locale: string, value: string): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
    new Date(`${value.slice(0, 10)}T00:00:00Z`),
  );
}

export function formatPeriod(locale: string, start: string, end: string): string {
  return `${formatDay(locale, start)} – ${formatDay(locale, end)}`;
}
