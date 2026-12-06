/**
 * What the leave calendar draws (M-03-T11), from the calendar API's answer: the absences of a
 * day, the holidays of the chosen province calendar, and the team overlap warnings (half or more
 * of a department away on a working day — flagged, never blocked).
 */
import type { CalendarAnswer, CalendarEntry, CalendarHoliday, LeaveType } from "./api";
import { between, isWeekend, ranges, type Iso } from "./dates";

/** One glyph per leave type, always shown with the type's name (never colour alone). */
export const TYPE_ICON: Record<LeaveType, string> = {
  vacation: "☀",
  sick: "✚",
  personal: "●",
  bereavement: "◆",
  family_responsibility: "♥",
  unpaid: "○",
  statutory: "★",
};

/** Tone per type (background of the bar; the icon and the name carry the meaning). */
export const TYPE_TONE: Record<LeaveType, string> = {
  vacation: "bg-surface-warning-subtle",
  sick: "bg-surface-danger-subtle",
  personal: "bg-surface-info-subtle",
  bereavement: "bg-surface-muted",
  family_responsibility: "bg-surface-accent-subtle",
  unpaid: "bg-surface",
  statutory: "bg-surface-success-subtle",
};

/** The absences on a day; a request over several days isn't drawn on its weekends and the
 * statutory holidays in ``off`` (they are not counted in it). */
export function entriesOn(
  answer: CalendarAnswer,
  day: Iso,
  { worker, off }: { worker?: string; off?: ReadonlyMap<Iso, unknown> } = {},
): CalendarEntry[] {
  return answer.entries.filter(
    (e) =>
      between(day, e.start_date, e.end_date) &&
      (worker === undefined || e.worker === worker) &&
      !(e.start_date !== e.end_date && (isWeekend(day) || off?.has(day))),
  );
}

/** Days off of the province calendar: the holiday's date and its observed day. */
export function holidayMap(
  holidays: CalendarHoliday[],
  province: string,
): Map<Iso, CalendarHoliday> {
  const map = new Map<Iso, CalendarHoliday>();
  for (const h of holidays) {
    if (h.jurisdiction !== province) continue;
    map.set(h.date, h);
    if (h.observed_on !== h.date) map.set(h.observed_on, h);
  }
  return map;
}

/** Province calendars on offer: the employees' provinces (most common first) and any other
 * jurisdiction with holidays in the answer (federal). */
export function provinceOptions(answer: CalendarAnswer): string[] {
  const counts = new Map<string, number>();
  for (const w of answer.workers) counts.set(w.province, (counts.get(w.province) ?? 0) + 1);
  for (const h of answer.holidays) if (!counts.has(h.jurisdiction)) counts.set(h.jurisdiction, 0);
  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .map(([p]) => p);
}

export interface Overlap {
  department: string;
  size: number;
  away: number;
  from: Iso;
  to: Iso;
}

/** Departments with half or more of their people (and at least two) away on working days. */
export function overlaps(answer: CalendarAnswer, days: Iso[], off: Set<Iso>): Overlap[] {
  const departments = new Map<string, { name: string; people: Set<string> }>();
  for (const w of answer.workers) {
    if (!w.department) continue;
    const found = departments.get(w.department.id) ?? {
      name: w.department.name,
      people: new Set(),
    };
    found.people.add(w.id);
    departments.set(w.department.id, found);
  }
  const out: Overlap[] = [];
  for (const { name, people } of departments.values()) {
    if (people.size < 2) continue;
    const awayByDay = new Map<Iso, number>();
    for (const day of days) {
      if (isWeekend(day) || off.has(day)) continue;
      const away = new Set(
        answer.entries
          .filter((e) => people.has(e.worker) && between(day, e.start_date, e.end_date))
          .map((e) => e.worker),
      ).size;
      if (away >= 2 && away * 2 >= people.size) awayByDay.set(day, away);
    }
    for (const [from, to] of ranges([...awayByDay.keys()])) {
      const away = Math.max(
        ...[...awayByDay.entries()].filter(([d]) => between(d, from, to)).map(([, n]) => n),
      );
      out.push({ department: name, size: people.size, away, from, to });
    }
  }
  return out.sort(
    (a, b) => a.from.localeCompare(b.from) || a.department.localeCompare(b.department),
  );
}
