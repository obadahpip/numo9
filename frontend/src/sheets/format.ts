/**
 * Cell formats and typed input per locale (L-01-T08). Formats are the stored `z` of a cell
 * (spec §1): `general`, `number`, `currency`, `percent`, `date`, `text`.
 *
 * | value 1234.5 | en-CA | fr-CA |
 * |---|---|---|
 * | general | 1234.5 | 1234,5 |
 * | number | 1,234.50 | 1 234,50 |
 * | currency | $1,234.50 | 1 234,50 $ |
 * | percent (0.125) | 12.5% | 12,5 % |
 * | date (46023) | 1 Jan 2026 | 1 janv. 2026 |
 *
 * Money and dates use the design system's formatters (`@numo9/ui`, A-10-T08), so a sheet shows
 * amounts exactly like every other screen. Typed input is read the same forgiving way as money
 * fields (`parseMoney`): `1 234,50` in fr-CA, `$1,234.50`, `(250)`, `12.5%`, `2026-03-31`.
 */
import {
  formatDate,
  formatMoney,
  intlLocale,
  parseDate,
  parseMoney,
  todayIn,
  type AppLocale,
} from "@numo9/ui";

import type { CellFormat, CellObject, StoredCell } from "./engine/cells";
import { ErrorValue, numberToText, type JsonValue, type Scalar } from "./engine/values";

/** Days between 1899-12-30 and 1970-01-01 (Excel's serial dates). */
const EPOCH_OFFSET = 25569;
const DAY_MS = 86_400_000;

export function serialToIso(serial: number): string {
  return new Date(Math.round((serial - EPOCH_OFFSET) * DAY_MS)).toISOString().slice(0, 10);
}

export function isoToSerial(iso: string): number {
  return Math.round(Date.parse(`${iso}T00:00:00Z`) / DAY_MS) + EPOCH_OFFSET;
}

export interface CellDisplay {
  text: string;
  align: "start" | "end" | "center";
  tone?: "error";
}

const grouped = new Map<string, Intl.NumberFormat>();
function numberFormat(locale: AppLocale, style: "decimal" | "percent"): Intl.NumberFormat {
  const key = `${intlLocale(locale)}|${style}`;
  let format = grouped.get(key);
  if (!format) {
    format = new Intl.NumberFormat(
      intlLocale(locale),
      style === "percent"
        ? { style: "percent", maximumFractionDigits: 2 }
        : { minimumFractionDigits: 2, maximumFractionDigits: 2 },
    );
    grouped.set(key, format);
  }
  return format;
}

/** A number in `format` for `locale`. */
export function formatNumberAs(value: number, format: CellFormat, locale: AppLocale): string {
  switch (format) {
    case "number":
      return numberFormat(locale, "decimal").format(value);
    case "currency":
      return formatMoney(value.toFixed(2), { locale });
    case "percent":
      return numberFormat(locale, "percent").format(value);
    case "date":
      return Number.isInteger(value) && value > 0 && value < 2_958_466
        ? formatDate(serialToIso(value), { locale })
        : numberToText(value);
    default: {
      // general: the engine's text form with the locale's decimal mark, no grouping.
      const text = numberToText(value);
      return intlLocale(locale) === "fr-CA" ? text.replace(".", ",") : text;
    }
  }
}

/** How a value shows in its cell. */
export function displayValue(
  value: Scalar | JsonValue | undefined,
  format: CellFormat | undefined,
  locale: AppLocale,
): CellDisplay {
  if (value === undefined || value === null || typeof value === "symbol") {
    return { text: "", align: "start" };
  }
  if (value instanceof ErrorValue) return { text: value.code, align: "center", tone: "error" };
  if (typeof value === "object" && "error" in value) {
    return { text: value.error, align: "center", tone: "error" };
  }
  if (typeof value === "boolean") return { text: value ? "TRUE" : "FALSE", align: "center" };
  if (typeof value === "number") {
    if (format === "text") return { text: numberToText(value), align: "start" };
    return { text: formatNumberAs(value, format ?? "general", locale), align: "end" };
  }
  return { text: value, align: "start" };
}

/** What a typed entry becomes: a formula, a literal and the format it implies. */
export type ParsedInput =
  | { kind: "empty" }
  | { kind: "formula"; formula: string }
  | { kind: "value"; value: number | string | boolean; format?: CellFormat };

const PLAIN_NUMBER = /^-?\d{1,15}(?:\.\d{1,10})?$/;

const DATE_LIKE = [
  /^\d{4}-\d{1,2}-\d{1,2}$/,
  /^\d{1,2}[/.]\d{1,2}[/.]\d{4}$/,
  /^\d{1,2}\s+\p{L}+\.?\s+\d{4}$/u,
  /^\p{L}+\.?\s+\d{1,2},?\s+\d{4}$/u,
];

/** Read what a person typed into a cell (`current` = the cell's format, kept when it fits). */
export function parseInput(
  raw: string,
  locale: AppLocale,
  current?: CellFormat,
  today?: string,
): ParsedInput {
  if (raw === "") return { kind: "empty" };
  if (raw.startsWith("'")) return { kind: "value", value: raw.slice(1), format: current };
  if (raw.startsWith("=") && raw.length > 1) return { kind: "formula", formula: raw };
  if (current === "text") return { kind: "value", value: raw };
  // Fast path (pastes of thousands of cells): a plain number reads the same in both locales.
  if (PLAIN_NUMBER.test(raw)) {
    return {
      kind: "value",
      value: Number(raw),
      format: current && current !== "general" ? current : undefined,
    };
  }
  const text = raw.trim();
  const upper = text.toUpperCase();
  if (upper === "TRUE" || upper === "FALSE") return { kind: "value", value: upper === "TRUE" };
  if (text.endsWith("%")) {
    const amount = parseMoney(text.slice(0, -1), { locale, fractionDigits: 10 });
    if (amount !== null) return { kind: "value", value: Number(amount) / 100, format: "percent" };
  }
  const amount = parseMoney(text, { locale, fractionDigits: 10 });
  if (amount !== null) {
    const money = /\$|\bCAD\b/i.test(text);
    return {
      kind: "value",
      value: Number(amount),
      format: money ? "currency" : current && current !== "general" ? current : undefined,
    };
  }
  if (DATE_LIKE.some((re) => re.test(text))) {
    const iso = parseDate(text, { locale, today: today ?? todayIn() });
    if (iso) return { kind: "value", value: isoToSerial(iso), format: "date" };
  }
  return { kind: "value", value: raw, format: current };
}

/** The text to edit for a stored cell (formula, or the value as people type it). */
export function editText(cell: StoredCell | undefined, locale: AppLocale): string {
  if (cell === undefined) return "";
  const object: CellObject = typeof cell === "object" ? cell : { v: cell };
  if (object.f) return object.f;
  const value = object.v;
  if (value === undefined) return "";
  if (typeof value === "number") {
    if (object.z === "date" && Number.isInteger(value)) return serialToIso(value);
    if (object.z === "percent") {
      return formatNumberAs(Number((value * 100).toPrecision(15)), "general", locale) + "%";
    }
    return formatNumberAs(value, "general", locale);
  }
  if (typeof value === "boolean") return value ? "TRUE" : "FALSE";
  if (typeof value === "string") return value.startsWith("=") ? `'${value}` : value;
  return "";
}
