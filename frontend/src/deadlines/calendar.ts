/**
 * Date arithmetic of the deadline calendar (O-04-T14) on ISO dates ("2026-07-31"), computed in UTC
 * so a day never shifts with the browser's time zone. Weeks start on Monday (Canadian business
 * calendars; ISO 8601).
 */
import type { Deadline } from "./api";

export type View = "agenda" | "week" | "month";

/** Agenda: from a week back to two months ahead of the anchor (the API's default window). */
export const AGENDA_BACK = 7;
export const AGENDA_AHEAD = 60;

function parts(iso: string): [number, number, number] {
  const [y, m, d] = iso.split("-").map(Number);
  return [y!, m!, d!];
}

function toIso(date: Date): string {
  return date.toISOString().slice(0, 10);
}

export function todayIso(now: Date = new Date()): string {
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60_000);
  return local.toISOString().slice(0, 10);
}

export function addDays(iso: string, days: number): string {
  const [y, m, d] = parts(iso);
  return toIso(new Date(Date.UTC(y, m - 1, d + days)));
}

/** ``iso`` plus ``months``, the day clipped to the month's last day (31 Jan + 1 → 28/29 Feb). */
export function addMonths(iso: string, months: number): string {
  const [y, m, d] = parts(iso);
  const last = new Date(Date.UTC(y, m - 1 + months + 1, 0)).getUTCDate();
  return toIso(new Date(Date.UTC(y, m - 1 + months, Math.min(d, last))));
}

/** 0 = Monday … 6 = Sunday. */
export function weekday(iso: string): number {
  const [y, m, d] = parts(iso);
  return (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
}

export function startOfWeek(iso: string): string {
  return addDays(iso, -weekday(iso));
}

export function startOfMonth(iso: string): string {
  return `${iso.slice(0, 8)}01`;
}

/** The weeks (Monday first) that cover ``iso``'s month: 4 to 6 rows of 7 days. */
export function monthGrid(iso: string): string[][] {
  const first = startOfMonth(iso);
  const last = addDays(addMonths(first, 1), -1);
  const weeks: string[][] = [];
  let day = startOfWeek(first);
  while (day <= last) {
    weeks.push(Array.from({ length: 7 }, (_, i) => addDays(day, i)));
    day = addDays(day, 7);
  }
  return weeks;
}

export function range(view: View, anchor: string): { from: string; to: string } {
  if (view === "month") {
    const weeks = monthGrid(anchor);
    return { from: weeks[0]![0]!, to: weeks[weeks.length - 1]![6]! };
  }
  if (view === "week") {
    const from = startOfWeek(anchor);
    return { from, to: addDays(from, 6) };
  }
  return { from: addDays(anchor, -AGENDA_BACK), to: addDays(anchor, AGENDA_AHEAD) };
}

/** The anchor after ← (``-1``) or → (``1``): a month, a week, or 30 days for the agenda. */
export function step(view: View, anchor: string, direction: 1 | -1): string {
  if (view === "month") return addMonths(startOfMonth(anchor), direction);
  if (view === "week") return addDays(anchor, 7 * direction);
  return addDays(anchor, 30 * direction);
}

/** Deadlines by due date, in the order received (the API sorts them). */
export function byDay(deadlines: Deadline[]): Map<string, Deadline[]> {
  const days = new Map<string, Deadline[]>();
  for (const item of deadlines) {
    const list = days.get(item.due_date) ?? [];
    list.push(item);
    days.set(item.due_date, list);
  }
  return days;
}

export function inMonth(iso: string, anchor: string): boolean {
  return iso.slice(0, 7) === anchor.slice(0, 7);
}
