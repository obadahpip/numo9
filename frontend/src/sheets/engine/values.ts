/**
 * Values, coercion and number rules (spec §3, §4: docs/architecture/sheets-formula-language.md).
 * Mirror of backend/numo9/sheets/formula/values.py — both pass the shared vectors.
 */
export const DIV0 = "#DIV/0!";
export const VALUE = "#VALUE!";
export const REF = "#REF!";
export const NAME = "#NAME?";
export const NA = "#N/A";
export const NUM = "#NUM!";
export const CIRC = "#CIRC";
export const ERROR = "#ERROR!";
/** Error literals a formula may contain (spec §2). */
export const ERROR_LITERALS = [DIV0, VALUE, REF, NAME, NA, NUM] as const;

export class ErrorValue {
  constructor(
    readonly code: string,
    readonly path: readonly string[] | null = null,
  ) {}
}

/** An empty cell. */
export const BLANK: unique symbol = Symbol("BLANK");
export type Blank = typeof BLANK;

export type Scalar = number | string | boolean | Blank | ErrorValue;

/** A rectangle of values (row-major); only functions take it. */
export class RangeValue {
  constructor(readonly rows: Scalar[][]) {}
  get height(): number {
    return this.rows.length;
  }
  get width(): number {
    return this.rows[0]?.length ?? 0;
  }
  cells(): Scalar[] {
    return this.rows.flat();
  }
}

export type Value = Scalar | RangeValue;

const NUMERIC_TEXT = /^[+-]?([0-9]+(\.[0-9]*)?|\.[0-9]+)([eE][+-]?[0-9]+)?$/;

export const isError = (value: unknown): value is ErrorValue => value instanceof ErrorValue;
export const isNumber = (value: unknown): value is number => typeof value === "number";

/** Finite `x` rounded to 15 significant digits, ties away from zero; `-0` → 0 (spec §4). */
export function round15(x: number): number {
  if (x === 0) return 0;
  return Number(x.toPrecision(15));
}

/** `x`, or `#NUM!` when it overflowed (spec §3). */
export function finite(x: number): number | ErrorValue {
  return Number.isFinite(x) ? x : new ErrorValue(NUM);
}

/** `[negative, digits, e]` of the 15-digit form `±d.ddd × 10^e` (no trailing zeros; x ≠ 0). */
export function digitsOf(x: number): [boolean, string, number] {
  const [mantissa = "0", exponent = "0"] = Math.abs(x).toExponential(14).split("e");
  const digits = mantissa.replace(".", "").replace(/0+$/, "") || "0";
  return [x < 0, digits, Number(exponent)];
}

/** Spec §4: positional for -10 < e < 15, else `1.5E+15`. */
export function numberToText(x: number): string {
  if (x === 0) return "0";
  const [negative, digits, e] = digitsOf(x);
  let text: string;
  if (e > -10 && e < 15) {
    let whole: string;
    let frac: string;
    if (e >= 0) {
      whole = digits.slice(0, e + 1).padEnd(e + 1, "0");
      frac = digits.slice(e + 1);
    } else {
      whole = "0";
      frac = "0".repeat(-e - 1) + digits;
    }
    text = whole + (frac ? `.${frac}` : "");
  } else {
    const mantissa = digits[0] + (digits.length > 1 ? `.${digits.slice(1)}` : "");
    text = `${mantissa}E${e >= 0 ? "+" : "-"}${String(Math.abs(e)).padStart(2, "0")}`;
  }
  return (negative ? "-" : "") + text;
}

/** ROUND (spec §4, §7): decimal digits of the 15-digit value, half away from zero. */
export function roundHalfAway(x: number, places: number): number {
  if (x === 0) return 0;
  const [negative, digits, e] = digitsOf(x);
  const keep = e + 1 + places;
  if (keep >= digits.length) return x;
  if (keep < 0) return 0;
  const kept = digits.slice(0, keep);
  let number = kept ? BigInt(kept) : 0n;
  if ((digits[keep] ?? "0") >= "5") number += 1n;
  const result = Number(`${negative ? "-" : ""}${number}e${e + 1 - keep}`);
  return result === 0 ? 0 : result;
}

export function textToNumber(text: string): number | ErrorValue {
  const trimmed = text.replace(/^ +| +$/g, "");
  if (!NUMERIC_TEXT.test(trimmed)) return new ErrorValue(VALUE);
  return finite(Number(trimmed));
}

export function toNumber(value: Scalar): number | ErrorValue {
  if (typeof value === "number") return value;
  if (value instanceof ErrorValue) return value;
  if (typeof value === "boolean") return value ? 1 : 0;
  if (value === BLANK) return 0;
  return textToNumber(value);
}

export function toText(value: Scalar): string | ErrorValue {
  if (typeof value === "string") return value;
  if (value instanceof ErrorValue) return value;
  if (typeof value === "boolean") return value ? "TRUE" : "FALSE";
  if (typeof value === "number") return numberToText(value);
  return "";
}

export function toBool(value: Scalar): boolean | ErrorValue {
  if (typeof value === "boolean") return value;
  if (value instanceof ErrorValue) return value;
  if (typeof value === "number") return value !== 0;
  if (value === BLANK) return false;
  const upper = value.toUpperCase();
  if (upper === "TRUE" || upper === "FALSE") return upper === "TRUE";
  return new ErrorValue(VALUE);
}

function rank(value: Scalar): number {
  if (typeof value === "boolean") return 2;
  if (typeof value === "string") return 1;
  return 0;
}

function blankLike(other: Scalar): Scalar {
  if (typeof other === "boolean") return false;
  if (typeof other === "string") return "";
  return 0;
}

/**
 * -1 / 0 / 1 (spec §3): blanks take the other side's type; number < text < boolean; text
 * case-insensitive; numbers in their 15-digit form. Callers handle errors first.
 */
export function compare(a: Scalar, b: Scalar): number {
  if (a === BLANK && b === BLANK) return 0;
  if (a === BLANK) a = blankLike(b);
  if (b === BLANK) b = blankLike(a);
  const ra = rank(a);
  const rb = rank(b);
  if (ra !== rb) return ra < rb ? -1 : 1;
  let x: string | number | boolean = a as string | number | boolean;
  let y: string | number | boolean = b as string | number | boolean;
  if (ra === 1) {
    x = (x as string).toLowerCase();
    y = (y as string).toLowerCase();
  } else if (ra === 0) {
    x = round15(x as number);
    y = round15(y as number);
  }
  if (x === y) return 0;
  return x < y ? -1 : 1;
}

/** A JSON value as stored (`v`) and in the vectors. */
export type JsonValue = number | string | boolean | { error: string; path?: string[] };

export function toJson(value: Scalar): JsonValue {
  if (value instanceof ErrorValue) {
    return value.path ? { error: value.code, path: [...value.path] } : { error: value.code };
  }
  if (value === BLANK) return 0;
  return value;
}

/** A stored literal or cached value as an engine value. */
export function fromJson(value: unknown): Scalar {
  if (typeof value === "boolean" || typeof value === "string" || typeof value === "number") {
    return value;
  }
  if (value && typeof value === "object" && "error" in value) {
    return new ErrorValue(String((value as { error: unknown }).error));
  }
  return BLANK;
}
