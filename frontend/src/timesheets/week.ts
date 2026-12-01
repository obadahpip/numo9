/** Week helpers of the timesheet (J-02-T08): weeks start on Monday; dates are ISO `YYYY-MM-DD`. */

/** The local calendar date of `value` as ISO. */
export function isoDate(value: Date): string {
  const y = value.getFullYear();
  const m = String(value.getMonth() + 1).padStart(2, "0");
  const d = String(value.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function parse(iso: string): Date {
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y!, m! - 1, d!);
}

export function addDays(iso: string, days: number): string {
  const day = parse(iso);
  day.setDate(day.getDate() + days);
  return isoDate(day);
}

/** The Monday of the week holding `iso`. */
export function mondayOf(iso: string): string {
  const day = parse(iso);
  const offset = (day.getDay() + 6) % 7; // Monday 0 … Sunday 6
  return addDays(iso, -offset);
}

/** The seven days of the week starting on `monday`. */
export function weekDays(monday: string): string[] {
  return Array.from({ length: 7 }, (_, i) => addDays(monday, i));
}

/** A `Date` at local noon of `iso` (formatting without time-zone drift). */
export function dateOf(iso: string): Date {
  const day = parse(iso);
  day.setHours(12);
  return day;
}
