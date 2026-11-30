/**
 * Units of measure (H-02) in the browser: the quantity parser mirror and unit helpers.
 *
 * `parseQuantity("2 box", units)` reads what is typed in a quantity cell exactly as the server's
 * `numo9.items.quantities` does — a number (thousands commas, up to 4 decimals, a minus for
 * credits) then an optional unit, with or without a space. The unit is found, case ignored, by
 * its code first, then by the aliases the units API sends (`bx`, `pcs`, names and plurals). The
 * backend's fixtures (`backend/tests/fixtures/items/quantity_parser.json`) check both.
 */

export type UnitDimension = "count" | "mass" | "volume" | "length" | "time";

export const UNIT_DIMENSIONS: readonly UnitDimension[] = [
  "count",
  "mass",
  "volume",
  "length",
  "time",
];

/** A unit as pickers and the parser use it (`unit_body` of numo9/items/units_api.py). */
export interface PickerUnit {
  id: string;
  code: string;
  name: string;
  dimension: UnitDimension;
  /** Lower-case tokens that also name the unit (`bx`, `boxes`), besides its code. */
  aliases?: readonly string[];
}

export type ParsedQuantity =
  | { ok: true; quantity: string; unit: PickerUnit | null; typed: string }
  | { ok: false; error: "invalid" | "unknown_unit"; typed: string };

/** Decimals a typed quantity may have (the lines' quantity). */
export const QUANTITY_PLACES = 4;

const PATTERN = /^\s*([+-]?(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?)\s*(\p{L}\S*)?\s*$/u;

/** The units by every token that names them: codes first, then aliases (first unit wins). */
export function unitLookup(units: readonly PickerUnit[]): Map<string, PickerUnit> {
  const lookup = new Map<string, PickerUnit>();
  for (const unit of units) {
    const code = unit.code.toLowerCase();
    if (!lookup.has(code)) lookup.set(code, unit);
  }
  for (const unit of units) {
    for (const alias of unit.aliases ?? []) {
      const token = alias.toLowerCase();
      if (!lookup.has(token)) lookup.set(token, unit);
    }
  }
  return lookup;
}

/** A plain decimal string: "1,500" → "1500", ".5" → "0.5", "2.50" → "2.5". */
function plain(number: string): string {
  const text = number.replace(/,/g, "");
  const negative = text.startsWith("-");
  const bare = text.replace(/^[+-]/, "");
  const [whole = "", fraction = ""] = bare.split(".");
  const trimmedFraction = fraction.replace(/0+$/, "");
  const trimmedWhole = whole.replace(/^0+(?=\d)/, "") || "0";
  const value = trimmedFraction ? `${trimmedWhole}.${trimmedFraction}` : trimmedWhole;
  return negative && value !== "0" ? `-${value}` : value;
}

export function parseQuantity(
  text: string,
  units: readonly PickerUnit[] | Map<string, PickerUnit>,
): ParsedQuantity {
  const typed = text ?? "";
  const match = PATTERN.exec(typed);
  const number = match?.[1] ?? "";
  if (!match || !/\d/.test(number)) return { ok: false, error: "invalid", typed };
  const fraction = number.split(".")[1] ?? "";
  if (fraction.length > QUANTITY_PLACES) return { ok: false, error: "invalid", typed };
  const token = (match[2] ?? "").trim();
  if (!token) return { ok: true, quantity: plain(number), unit: null, typed };
  const lookup = units instanceof Map ? units : unitLookup(units);
  const unit = lookup.get(token.toLowerCase()) ?? null;
  if (!unit) return { ok: false, error: "unknown_unit", typed: token };
  return { ok: true, quantity: plain(number), unit, typed: token };
}

/** "24", "2.5", "0.0833": a decimal string without trailing zeros, for "2 box = 24 ea". */
export function formatQuantity(value: string | number, locale = "en-CA"): string {
  const number = typeof value === "number" ? value : Number(value);
  if (!Number.isFinite(number)) return String(value);
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 6 }).format(number);
}
