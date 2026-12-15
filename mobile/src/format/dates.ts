/**
 * Dates and times (Y-01-T11) — shown in the ORGANISATION's time zone, formatted like the web app:
 *
 * | style | en-CA | fr-CA |
 * |---|---|---|
 * | "medium" (default, web lists/details) | `26 Oct 2026` | `26 oct. 2026` |
 * | "long" | `October 26, 2026` | `26 octobre 2026` |
 * | "short" (ISO) | `2026-10-26` | `2026-10-26` |
 *
 * Calendar dates from the API (`"2026-10-26"`) never shift with the zone; instants (`Date` or an
 * ISO date-time string) are shown in `timeZone` (default America/Toronto).
 */
import {
  DEFAULT_TIME_ZONE,
  date as i18nDate,
  formatLocale,
  time as i18nTime,
} from "@numo9/i18n-format";

import type { MobileLocale } from "@/i18n";

import { message } from "./messages";

export { DEFAULT_TIME_ZONE };

/** `YYYY-MM-DD`. */
export type IsoDate = string;
export type DateValue = IsoDate | Date | string;
export type DateStyle = "medium" | "long" | "short";
export type TimeFormat = "12h" | "24h";

const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;

export function isIsoDate(value: unknown): value is IsoDate {
  if (typeof value !== "string") return false;
  const match = ISO_DATE.exec(value);
  if (!match) return false;
  const d = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
  return d.getUTCMonth() === Number(match[2]) - 1 && d.getUTCDate() === Number(match[3]);
}

function instant(value: Date | string): Date {
  const result = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(result.getTime())) throw new RangeError(`Not a date-time: "${String(value)}"`);
  return result;
}

/** The calendar date of an instant in a time zone. */
export function isoDateIn(value: Date | string, timeZone: string = DEFAULT_TIME_ZONE): IsoDate {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(instant(value));
}

/** Today's date in the organisation's time zone. */
export function todayIn(timeZone: string = DEFAULT_TIME_ZONE, now: Date = new Date()): IsoDate {
  return isoDateIn(now, timeZone);
}

function utc(value: IsoDate): Date {
  const match = ISO_DATE.exec(value);
  if (!match || !isIsoDate(value)) throw new RangeError(`Not an ISO date: "${value}"`);
  return new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
}

export function addDays(value: IsoDate, days: number): IsoDate {
  const d = utc(value);
  d.setUTCDate(d.getUTCDate() + days);
  return d.toISOString().slice(0, 10);
}

/** Whole days from `a` to `b` (b − a). */
export function daysBetween(a: IsoDate, b: IsoDate): number {
  return Math.round((utc(b).getTime() - utc(a).getTime()) / 86_400_000);
}

export interface FormatDateOptions {
  style?: DateStyle;
  /** The organisation's time zone, for instants. */
  timeZone?: string;
}

/** A date: `26 Oct 2026` / `26 oct. 2026` by default (see the table above). */
export function formatDate(
  value: DateValue,
  locale: MobileLocale,
  { style = "medium", timeZone = DEFAULT_TIME_ZONE }: FormatDateOptions = {},
): string {
  const calendar = typeof value === "string" && ISO_DATE.test(value);
  if (calendar && !isIsoDate(value)) throw new RangeError(`Not an ISO date: "${value}"`);
  const iso = calendar ? value : isoDateIn(value, timeZone);
  if (style !== "medium") return i18nDate(iso, locale, { style });
  const parts = new Intl.DateTimeFormat(formatLocale(locale), {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).formatToParts(utc(iso));
  const get = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? "";
  return `${get("day")} ${get("month")} ${get("year")}`;
}

export interface FormatTimeOptions {
  timeZone?: string;
  /** The user's preference; default 12 h in English, 24 h in French. */
  timeFormat?: TimeFormat;
}

/** `4:33 p.m.` / `16 h 33` — an instant in the organisation's time zone, or a clock time "16:33". */
export function formatTime(
  value: Date | string,
  locale: MobileLocale,
  { timeZone = DEFAULT_TIME_ZONE, timeFormat }: FormatTimeOptions = {},
): string {
  if (typeof value === "string" && /^\d{2}:\d{2}(:\d{2})?$/.test(value)) {
    return i18nTime(value, locale, { timeFormat });
  }
  return i18nTime(instant(value), locale, { timeZone, timeFormat });
}

/** `26 Oct 2026, 4:33 p.m.` / `26 oct. 2026, 16 h 33` (history, audit). */
export function formatDateTime(
  value: Date | string,
  locale: MobileLocale,
  options: FormatTimeOptions & { style?: DateStyle } = {},
): string {
  const at = instant(value);
  return `${formatDate(at, locale, options)}, ${formatTime(at, locale, options)}`;
}

export interface RelativeOptions {
  /** The organisation's time zone (what "today" means). */
  timeZone?: string;
  now?: Date;
  timeFormat?: TimeFormat;
}

/**
 * Relative date for lists and "Updated …" labels:
 * - calendar dates: "Today", "Yesterday", "Tomorrow", "3 days ago", "in 3 days" (within a
 *   week), else the date;
 * - instants: "Just now", "5 min ago", "2 h ago" (same day), "Yesterday at 4:33 p.m.", else the
 *   date.
 */
export function formatRelative(
  value: DateValue,
  locale: MobileLocale,
  { timeZone = DEFAULT_TIME_ZONE, now = new Date(), timeFormat }: RelativeOptions = {},
): string {
  const today = todayIn(timeZone, now);
  const relDay = (iso: IsoDate): string | null => {
    const diff = daysBetween(today, iso);
    if (diff === 0) return message(locale, "mobileUi.relative.today");
    if (diff === -1) return message(locale, "mobileUi.relative.yesterday");
    if (diff === 1) return message(locale, "mobileUi.relative.tomorrow");
    if (diff < 0 && diff > -7)
      return message(locale, "mobileUi.relative.daysAgo", { count: -diff });
    if (diff > 0 && diff < 7) return message(locale, "mobileUi.relative.inDays", { count: diff });
    return null;
  };
  if (typeof value === "string" && ISO_DATE.test(value)) {
    return relDay(value) ?? formatDate(value, locale);
  }
  const at = instant(value);
  const seconds = Math.round((now.getTime() - at.getTime()) / 1000);
  const day = isoDateIn(at, timeZone);
  if (seconds >= -60 && seconds < 60) return message(locale, "mobileUi.relative.justNow");
  if (seconds > 0 && seconds < 3600) {
    return message(locale, "mobileUi.relative.minutesAgo", { count: Math.floor(seconds / 60) });
  }
  if (seconds > 0 && day === today) {
    return message(locale, "mobileUi.relative.hoursAgo", { count: Math.floor(seconds / 3600) });
  }
  if (daysBetween(today, day) === -1) {
    return message(locale, "mobileUi.relative.yesterdayAt", {
      time: formatTime(at, locale, { timeZone, timeFormat }),
    });
  }
  return formatDate(at, locale, { timeZone });
}
