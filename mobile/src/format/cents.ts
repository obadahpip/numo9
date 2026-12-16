/**
 * Exact money arithmetic helpers (Y-01-T11). The API sends decimal strings ("1017.00"); the app
 * keeps integer cents and never uses binary floating point for money.
 */

const DECIMAL = /^([+-])?(\d+)(?:\.(\d+))?$/;

export type Cents = number | bigint;

/** Parse an API decimal string to integer cents, half away from zero past 2 places. */
export function toCents(value: string): number {
  const match = DECIMAL.exec(value.trim());
  if (!match) throw new RangeError(`Not a decimal amount: "${value}"`);
  const [, sign, whole = "0", fraction = ""] = match;
  let cents = BigInt(whole) * 100n + BigInt((fraction + "00").slice(0, 2));
  if (fraction.length > 2 && Number(fraction[2]) >= 5) cents += 1n;
  const result = sign === "-" ? -cents : cents;
  if (result > BigInt(Number.MAX_SAFE_INTEGER) || result < -BigInt(Number.MAX_SAFE_INTEGER)) {
    throw new RangeError(`Amount out of range: "${value}"`);
  }
  return Number(result) || 0; // never -0
}

/** Integer cents to the API's decimal string: -101700 → "-1017.00". */
export function centsToDecimal(cents: Cents): string {
  if (typeof cents === "number" && !Number.isSafeInteger(cents)) {
    throw new RangeError(`Cents must be a safe integer: ${cents}`);
  }
  const value = BigInt(cents);
  const negative = value < 0n;
  const abs = negative ? -value : value;
  const text = `${abs / 100n}.${(abs % 100n).toString().padStart(2, "0")}`;
  return negative ? `-${text}` : text;
}
