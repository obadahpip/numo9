/** "2026-12-01T14:00:00+00:00" → "December 1, 2026" / "1 décembre 2026" (Eastern time). */
export function longDate(iso: string, locale: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "America/Toronto" }).format(
    date,
  );
}
