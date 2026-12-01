/**
 * Exact decimal arithmetic for the schedule engine port (FN-02-T13), on `bigint` — no floats.
 *
 * - Money is whole **cents** (`bigint`), written back as `"1234.56"` like Python's `str(Decimal)`.
 * - A rate is a `Ratio` (numerator / denominator, both `bigint`): every value the engine needs is
 *   rational, so products and quotients are exact and are rounded only where the Python engine
 *   rounds (half-up to the cent per line; 28 significant digits half-even for a rate).
 */

export interface Ratio {
  readonly num: bigint;
  readonly den: bigint; // always > 0
}

const TEN = 10n;

function abs(value: bigint): bigint {
  return value < 0n ? -value : value;
}

function gcd(a: bigint, b: bigint): bigint {
  let x = abs(a);
  let y = abs(b);
  while (y) [x, y] = [y, x % y];
  return x || 1n;
}

export function ratio(num: bigint, den: bigint = 1n): Ratio {
  if (den === 0n) throw new RangeError("division by zero");
  const sign = den < 0n ? -1n : 1n;
  const g = gcd(num, den);
  return { num: (sign * num) / g, den: (sign * den) / g };
}

/** `"0.0699"`, `"-12.5"`, `"3"` → an exact ratio. */
export function parseDecimal(text: string): Ratio {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(text.trim());
  if (!match) throw new SyntaxError(`not a decimal: ${text}`);
  const [, sign, whole, fraction = ""] = match;
  const num = BigInt(`${whole}${fraction}`) * (sign ? -1n : 1n);
  return ratio(num, TEN ** BigInt(fraction.length));
}

export const ZERO: Ratio = { num: 0n, den: 1n };
export const ONE: Ratio = { num: 1n, den: 1n };

export const add = (a: Ratio, b: Ratio): Ratio =>
  ratio(a.num * b.den + b.num * a.den, a.den * b.den);
export const sub = (a: Ratio, b: Ratio): Ratio =>
  ratio(a.num * b.den - b.num * a.den, a.den * b.den);
export const mul = (a: Ratio, b: Ratio): Ratio => ratio(a.num * b.num, a.den * b.den);
export const div = (a: Ratio, b: Ratio): Ratio => ratio(a.num * b.den, a.den * b.num);
export const isZero = (a: Ratio): boolean => a.num === 0n;

export function powInt(base: Ratio, exponent: number): Ratio {
  return { num: base.num ** BigInt(exponent), den: base.den ** BigInt(exponent) };
}

/** Integer division rounded half away from zero (Python's ROUND_HALF_UP). */
export function divHalfUp(num: bigint, den: bigint): bigint {
  const negative = num < 0n !== den < 0n;
  const n = abs(num);
  const d = abs(den);
  const q = (2n * n + d) / (2n * d);
  return negative ? -q : q;
}

/** Half-up to the cent: whole cents. */
export function toCents(value: Ratio): bigint {
  return divHalfUp(value.num * 100n, value.den);
}

export function centsToRatio(cents: bigint): Ratio {
  return ratio(cents, 100n);
}

/** `"1234.56"`, `"-0.05"`, `"0.00"` — Python's `str()` of a two-decimal `Decimal`. */
export function formatCents(cents: bigint): string {
  const sign = cents < 0n ? "-" : "";
  const value = abs(cents);
  return `${sign}${value / 100n}.${String(value % 100n).padStart(2, "0")}`;
}

export function parseCents(text: string): bigint {
  return toCents(parseDecimal(text));
}

function digits(value: bigint): number {
  return abs(value).toString().length;
}

/**
 * `value` rounded to `significant` significant digits, half to even (Python's decimal context,
 * `prec=28`). Exact: the result is a terminating decimal.
 */
export function roundSignificant(value: Ratio, significant = 28): Ratio {
  if (value.num === 0n) return ZERO;
  // scale so that the integer part has exactly `significant` digits
  let exponent = significant - (digits(value.num) - digits(value.den));
  const scaled = (e: number): Ratio =>
    e >= 0
      ? ratio(value.num * TEN ** BigInt(e), value.den)
      : ratio(value.num, value.den * TEN ** BigInt(-e));
  let s = scaled(exponent);
  while (digits(s.num / s.den) > significant) s = scaled(--exponent);
  while (digits(s.num / s.den) < significant) s = scaled(++exponent);
  const negative = s.num < 0n;
  const n = abs(s.num);
  let q = n / s.den;
  const r2 = 2n * (n % s.den);
  if (r2 > s.den || (r2 === s.den && q % 2n === 1n)) q += 1n;
  const signed = negative ? -q : q;
  return exponent >= 0
    ? ratio(signed, TEN ** BigInt(exponent))
    : ratio(signed * TEN ** BigInt(-exponent), 1n);
}

/** ⌊value^(1/n) · 10^places⌋ / 10^places by integer Newton iteration (value > 0). */
export function nthRoot(value: Ratio, n: number, places = 80): Ratio {
  const big = BigInt(n);
  const scaled = (value.num * TEN ** BigInt(places * n)) / value.den;
  let x = 1n << BigInt(Math.ceil(scaled.toString(2).length / n) + 1);
  for (;;) {
    const y = ((big - 1n) * x + scaled / x ** (big - 1n)) / big;
    if (y >= x) break;
    x = y;
  }
  return ratio(x, TEN ** BigInt(places));
}

export function compare(a: Ratio, b: Ratio): number {
  const left = a.num * b.den;
  const right = b.num * a.den;
  return left < right ? -1 : left > right ? 1 : 0;
}
