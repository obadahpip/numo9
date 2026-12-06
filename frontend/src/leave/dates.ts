/**
 * Calendar arithmetic of the leave screens (M-03-T11) on ISO dates (`YYYY-MM-DD`), in UTC so a
 * day never shifts with the browser's time zone. Weeks start on Monday (Canadian business
 * calendars, wireframe m03-320).
 */
export type Iso = string;

function toDate(iso: Iso): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(Date.UTC(y!, (m ?? 1) - 1, d ?? 1));
}

function toIso(date: Date): Iso {
  return date.toISOString().slice(0, 10);
}

export function addDays(iso: Iso, days: number): Iso {
  const date = toDate(iso);
  date.setUTCDate(date.getUTCDate() + days);
  return toIso(date);
}

/** Monday = 0 … Sunday = 6. */
export function weekday(iso: Iso): number {
  return (toDate(iso).getUTCDay() + 6) % 7;
}

export function isWeekend(iso: Iso): boolean {
  return weekday(iso) >= 5;
}

export function startOfWeek(iso: Iso): Iso {
  return addDays(iso, -weekday(iso));
}

export function monthOf(iso: Iso): { year: number; month: number } {
  const date = toDate(iso);
  return { year: date.getUTCFullYear(), month: date.getUTCMonth() + 1 };
}

export function firstOfMonth(iso: Iso): Iso {
  return `${iso.slice(0, 7)}-01`;
}

/** The same day in the month `months` later, clamped to that month's last day. */
export function addMonths(iso: Iso, months: number): Iso {
  const { year, month } = monthOf(iso);
  const day = Number(iso.slice(8, 10));
  const target = new Date(Date.UTC(year, month - 1 + months, 1));
  const last = new Date(
    Date.UTC(target.getUTCFullYear(), target.getUTCMonth() + 1, 0),
  ).getUTCDate();
  target.setUTCDate(Math.min(day, last));
  return toIso(target);
}

export function sameMonth(a: Iso, b: Iso): boolean {
  return a.slice(0, 7) === b.slice(0, 7);
}

/** The weeks (Monday … Sunday) covering the month of `iso`: 4 to 6 rows of 7 dates. */
export function monthGrid(iso: Iso): Iso[][] {
  const first = firstOfMonth(iso);
  const last = addDays(addMonths(first, 1), -1);
  const weeks: Iso[][] = [];
  for (let day = startOfWeek(first); day <= last; day = addDays(day, 7)) {
    weeks.push(Array.from({ length: 7 }, (_, n) => addDays(day, n)));
  }
  return weeks;
}

/** The 7 dates of the week of `iso`. */
export function weekOf(iso: Iso): Iso[] {
  const start = startOfWeek(iso);
  return Array.from({ length: 7 }, (_, n) => addDays(start, n));
}

export function between(day: Iso, start: Iso, end: Iso): boolean {
  return start <= day && day <= end;
}

/** Inclusive ranges of consecutive dates: `["2026-12-21", "2026-12-22", "2026-12-24"]` →
 * `[["2026-12-21", "2026-12-22"], ["2026-12-24", "2026-12-24"]]`. */
export function ranges(days: Iso[]): [Iso, Iso][] {
  const sorted = [...new Set(days)].sort();
  const out: [Iso, Iso][] = [];
  for (const day of sorted) {
    const last = out[out.length - 1];
    if (last && addDays(last[1], 1) === day) last[1] = day;
    else out.push([day, day]);
  }
  return out;
}

/** Today in Toronto (the product's default zone) as an ISO date. */
export function today(): Iso {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Toronto",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

/** Short date ("Dec 21" / "21 déc.") in the locale. */
export function shortDate(iso: Iso, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(toDate(iso));
}

/** "December 2026" / "décembre 2026". */
export function monthLabel(iso: Iso, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(toDate(iso));
}

/** Full date for screen readers ("Monday, December 21, 2026"). */
export function longDate(iso: Iso, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    weekday: "long",
    month: "long",
    day: "numeric",
    year: "numeric",
    timeZone: "UTC",
  }).format(toDate(iso));
}

/** Weekday names Monday … Sunday ("Mon" / "lun."). */
export function weekdayNames(locale: string, width: "short" | "long" = "short"): string[] {
  return weekOf("2026-12-21").map((iso) =>
    new Intl.DateTimeFormat(locale, { weekday: width, timeZone: "UTC" }).format(toDate(iso)),
  );
}
