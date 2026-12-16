/**
 * Percentages (Y-01-T11) on @numo9/i18n-format: "12.5%" / "12,5 %".
 * The API sends either a ratio ("0.125") or percentage points ("13.000" for a tax rate).
 */
import { percent } from "@numo9/i18n-format";

import type { MobileLocale } from "@/i18n";

export interface FormatPercentOptions {
  /** The value is in percentage points ("13" = 13 %), not a ratio. */
  points?: boolean;
  maxFractionDigits?: number;
}

/** "13" → "0.13" exactly (string shift, no float). */
function pointsToRatio(value: string): string {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(value.trim());
  if (!match) throw new RangeError(`Not a decimal: "${value}"`);
  const [, sign = "", whole = "0", fraction = ""] = match;
  const digits = whole.padStart(3, "0");
  const ratio = `${digits.slice(0, -2).replace(/^0+(?=\d)/, "")}.${digits.slice(-2)}${fraction}`;
  return `${sign}${ratio}`;
}

export function formatPercent(
  value: string | number,
  locale: MobileLocale,
  { points = false, maxFractionDigits = 2 }: FormatPercentOptions = {},
): string {
  const ratio = points ? pointsToRatio(String(value)) : value;
  return percent(ratio, locale, { maxFractionDigits });
}
