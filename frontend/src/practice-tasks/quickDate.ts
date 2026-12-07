/**
 * Natural due dates for quick-add (O-06-T09): "Prepare HST return fri" → title "Prepare HST
 * return", due the coming Friday. Parsed with chrono-node (English, plus French for fr-CA) against
 * **today in the client's time zone** (else the practice's): at 10 p.m. on Friday in Toronto it is
 * already Saturday in UTC, and "tomorrow" must still mean Saturday. Dates are always forward
 * ("fri" on a Monday = this Friday; on a Friday = today). Recognised: weekdays (fri, friday,
 * next monday), today / tomorrow, "in 3 days", ISO dates (2026-11-14) and day + month (14 nov).
 * The date words are removed from the title (with a dangling "by" / "on" / "due" before them).
 */
import * as chrono from "chrono-node";

export interface QuickDate {
  title: string;
  /** ISO date (`YYYY-MM-DD`) or null when the text names no date. */
  due: string | null;
}

/** Today's calendar date in `timeZone` at `now`. */
export function todayIn(
  timeZone: string,
  now: Date = new Date(),
): { y: number; m: number; d: number } {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(now);
  const get = (type: string) => Number(parts.find((p) => p.type === type)?.value);
  return { y: get("year"), m: get("month"), d: get("day") };
}

const pad = (n: number) => String(n).padStart(2, "0");

export function parseQuickDate(
  text: string,
  {
    timeZone,
    now = new Date(),
    locale = "en-CA",
  }: { timeZone: string; now?: Date; locale?: string },
): QuickDate {
  const clean = text.replace(/\s+/g, " ").trim();
  const today = todayIn(timeZone, now);
  // noon of the client's today, as a local Date: chrono reasons in calendar days from it
  const reference = new Date(today.y, today.m - 1, today.d, 12, 0, 0);
  const parsers = locale.toLowerCase().startsWith("fr") ? [chrono.fr, chrono.en] : [chrono.en];
  for (const parser of parsers) {
    const found = parser.parse(clean, reference, { forwardDate: true });
    // a month alone ("November") or a year is a word of the title, not a due date
    const hit = found
      .filter((r) => r.start.isCertain("day") || r.start.isCertain("weekday"))
      .at(-1);
    if (!hit) continue;
    const y = hit.start.get("year");
    const m = hit.start.get("month");
    const d = hit.start.get("day");
    if (!y || !m || !d) continue;
    const before = clean.slice(0, hit.index).replace(/\s*\b(by|on|due|pour|le|d'ici)\s*$/i, "");
    const after = clean.slice(hit.index + hit.text.length);
    const title = `${before} ${after}`.replace(/\s+/g, " ").trim();
    return { title: title || clean, due: `${y}-${pad(m)}-${pad(d)}` };
  }
  return { title: clean, due: null };
}
