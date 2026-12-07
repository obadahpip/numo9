/**
 * Locale formatting on `Intl.*` (X-01-T07, ADR-0021) — identical output to the backend's
 * `numo9.i18n.fmt` (Babel / CLDR) for the cases in `i18n_format_cases.json`.
 *
 * - Amounts are decimal strings (`"1234.56"`), formatted without binary floating point; rounding
 *   is half-up (Intl `halfExpand`), a negative amount that rounds to zero prints as zero.
 * - Spaces: U+00A0 in numbers, amounts and percentages (never U+202F, which varies between ICU
 *   versions); plain spaces in times (`16 h 33`, `4:33 p.m.`).
 * - Locales: `en-CA`, `fr-CA`; any other tag (`fr`, `fr_CA`, `en-XA`) maps to one of them.
 */

export type FormatLocale = "en-CA" | "fr-CA";
export type TimeFormat = "12h" | "24h";
export type Amount = string | number | bigint;

const NBSP = " ";
const NNBSP = " ";
const DECIMAL = /^-?\d+(\.\d+)?$/;
const ISO_DATE = /^(\d{4})-(\d{2})-(\d{2})$/;
const CLOCK = /^(\d{2}):(\d{2})(?::(\d{2}))?$/;

export const DEFAULT_TIME_ZONE = "America/Toronto";

/** `fr`, `fr_CA`, `FR-fr` → fr-CA; everything else (incl. the pseudo-locale en-XA) → en-CA. */
export function formatLocale(tag: string | null | undefined): FormatLocale {
  return (tag ?? "").trim().toLowerCase().replace("_", "-").startsWith("fr") ? "fr-CA" : "en-CA";
}

function numberSpaces(text: string): string {
  return text.replaceAll(NNBSP, NBSP).replace(/(\d) (?=\d)/g, `$1${NBSP}`);
}

function timeSpaces(text: string): string {
  return text.replaceAll(NNBSP, " ").replaceAll(NBSP, " ");
}

function decimalString(amount: Amount): string {
  if (typeof amount === "bigint") return amount.toString();
  if (typeof amount === "number") {
    if (!Number.isFinite(amount)) throw new RangeError(`Not a finite amount: ${amount}`);
    return String(amount);
  }
  const trimmed = amount.trim();
  if (!DECIMAL.test(trimmed)) throw new RangeError(`Not a decimal amount: "${amount}"`);
  return trimmed;
}

const cache = new Map<string, Intl.NumberFormat>();

function numberFormat(locale: string, options: Intl.NumberFormatOptions): Intl.NumberFormat {
  const key = `${locale}|${JSON.stringify(options)}`;
  let format = cache.get(key);
  if (!format) {
    format = new Intl.NumberFormat(formatLocale(locale), options);
    cache.set(key, format);
  }
  return format;
}

/** Format a decimal string exactly; "-0.00" (a negative rounding to zero) → "0.00". */
function exact(format: Intl.NumberFormat, value: string): string {
  const formatted = format.format(value as unknown as number);
  if (value.startsWith("-") && !/[1-9]/.test(formatted.replace(/[^\d]/g, ""))) {
    return format.format(value.slice(1) as unknown as number);
  }
  return formatted;
}

export interface MoneyOptions {
  /** ISO 4217; default CAD. Other currencies print their symbol: `US$1,234.56`, `1 234,56 $ US`. */
  currency?: string;
  /** Negative amounts in parentheses, as on financial statements: `($1,234.56)`. */
  accounting?: boolean;
}

/** `$1,234.56` / `1 234,56 $`. */
export function money(amount: Amount, locale: string, options: MoneyOptions = {}): string {
  const format = numberFormat(locale, {
    style: "currency",
    currency: (options.currency ?? "CAD").toUpperCase(),
    currencySign: options.accounting ? "accounting" : "standard",
    roundingMode: "halfExpand",
  });
  return numberSpaces(exact(format, decimalString(amount)));
}

/** `1,234.5` / `1 234,5` — up to `maxFractionDigits` (default 4), trailing zeros dropped. */
export function decimal(
  value: Amount,
  locale: string,
  { maxFractionDigits = 4 }: { maxFractionDigits?: number } = {},
): string {
  const format = numberFormat(locale, {
    maximumFractionDigits: maxFractionDigits,
    roundingMode: "halfExpand",
  });
  return numberSpaces(exact(format, decimalString(value)));
}

/** A ratio as a percentage: `0.125` → `12.5%` / `12,5 %`. */
export function percent(
  value: Amount,
  locale: string,
  { maxFractionDigits = 2 }: { maxFractionDigits?: number } = {},
): string {
  const format = numberFormat(locale, {
    style: "percent",
    maximumFractionDigits: maxFractionDigits,
    roundingMode: "halfExpand",
  });
  return numberSpaces(exact(format, decimalString(value)));
}

export interface DateOptions {
  /** `short`: ISO `2026-11-07` (CLDR en-CA / fr-CA); `long`: `November 7, 2026` / `7 novembre 2026`. */
  style?: "short" | "long";
  /** For `Date` instants: the zone to show them in (default America/Toronto). */
  timeZone?: string;
}

/** A calendar date (`YYYY-MM-DD`, never shifted) or an instant shown in `timeZone`. */
export function date(value: string | Date, locale: string, options: DateOptions = {}): string {
  let instant: Date;
  let zone: string;
  if (typeof value === "string") {
    const match = ISO_DATE.exec(value);
    if (!match) throw new RangeError(`Not an ISO date: "${value}"`);
    instant = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])));
    zone = "UTC";
  } else {
    instant = value;
    zone = options.timeZone ?? DEFAULT_TIME_ZONE;
  }
  return new Intl.DateTimeFormat(formatLocale(locale), {
    dateStyle: options.style ?? "short",
    timeZone: zone,
  }).format(instant);
}

export interface TimeOptions {
  /** The user's preference; default 24 h in French, 12 h in English. */
  timeFormat?: TimeFormat;
  timeZone?: string;
}

/** `4:33 p.m.` / `16:33` (en-CA), `16 h 33` / `4 h 33 p.m.` (fr-CA). A clock time `"HH:MM"` or an instant. */
export function time(value: string | Date, locale: string, options: TimeOptions = {}): string {
  const tag = formatLocale(locale);
  const hours = options.timeFormat ?? (tag === "fr-CA" ? "24h" : "12h");
  let instant: Date;
  let zone: string;
  if (typeof value === "string") {
    const match = CLOCK.exec(value);
    if (!match) throw new RangeError(`Not a clock time: "${value}"`);
    instant = new Date(Date.UTC(2000, 0, 1, Number(match[1]), Number(match[2])));
    zone = "UTC";
  } else {
    instant = value;
    zone = options.timeZone ?? DEFAULT_TIME_ZONE;
  }
  return timeSpaces(
    new Intl.DateTimeFormat(tag, {
      hour: hours === "24h" ? "2-digit" : "numeric",
      minute: "2-digit",
      hourCycle: hours === "24h" ? "h23" : "h12",
      timeZone: zone,
    }).format(instant),
  );
}

/** An instant in `timeZone`: `November 7, 2026, 4:33 p.m.` / `7 novembre 2026, 16 h 33`. */
export function dateTime(
  value: string | Date,
  locale: string,
  options: TimeOptions & { style?: "short" | "long" } = {},
): string {
  const instant = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(instant.getTime())) throw new RangeError(`Not a date-time: "${String(value)}"`);
  const timeZone = options.timeZone ?? DEFAULT_TIME_ZONE;
  return `${date(instant, locale, { style: options.style ?? "long", timeZone })}, ${time(
    instant,
    locale,
    { timeFormat: options.timeFormat, timeZone },
  )}`;
}

/** One case of the shared fixture file (`i18n_format_cases.json`). */
export interface FormatCase {
  fn: "money" | "decimal" | "percent" | "date" | "time" | "dateTime";
  value: string;
  locale: FormatLocale;
  options?: Record<string, string | boolean | number>;
  expected: string;
}

/** Run a fixture case with this package's functions (Vitest; pytest does the same in Python). */
export function runCase(entry: FormatCase): string {
  const options = (entry.options ?? {}) as never;
  switch (entry.fn) {
    case "money":
      return money(entry.value, entry.locale, options);
    case "decimal":
      return decimal(entry.value, entry.locale, options);
    case "percent":
      return percent(entry.value, entry.locale, options);
    case "date":
      return date(entry.value, entry.locale, options);
    case "time":
      return time(entry.value, entry.locale, options);
    case "dateTime":
      return dateTime(entry.value, entry.locale, options);
  }
}
