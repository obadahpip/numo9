/**
 * Amount entry logic (Y-01-T07), pure so it is unit-tested without rendering.
 *
 * Keypad ("automatic decimal"): digits fill in from the cents — 1, 0, 1, 7, 0, 0 → $1,017.00 —
 * until the separator key is pressed; then the digits typed so far are dollars and up to two
 * more are cents (1, 2, separator, 5 → $12.50). Typed/pasted text (`parseAmountInput`) accepts
 * both conventions: "1 017,50" and "1,017.50"; a decimal comma always works in fr-CA.
 * Amounts are integer cents — never floats.
 */
import type { MobileLocale } from "@/i18n";

export type AmountKey =
  "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "00" | "sep" | "back" | "clear";

/** Raw keypad entry: digits and at most one "." (the separator key). */
export type AmountEntry = string;

export const MAX_AMOUNT_DIGITS = 11; // up to $999,999,999.99

export function applyAmountKey(entry: AmountEntry, key: AmountKey): AmountEntry {
  if (key === "clear") return "";
  if (key === "back") return entry.slice(0, -1);
  const separatorAt = entry.indexOf(".");
  if (key === "sep") {
    if (separatorAt >= 0) return entry;
    return entry === "" ? "0." : `${entry}.`;
  }
  const digits = entry.replace(".", "").length;
  let next = entry;
  for (const digit of key) {
    if (separatorAt >= 0 && next.length - separatorAt > 2) break; // two decimals max
    if (digits + (next.length - entry.length) >= MAX_AMOUNT_DIGITS) break;
    if (next === "" && digit === "0") continue; // no leading zeros in automatic-decimal mode
    next += digit;
  }
  return next;
}

/** Integer cents of a keypad entry. */
export function entryToCents(entry: AmountEntry): number {
  if (!entry) return 0;
  const separatorAt = entry.indexOf(".");
  if (separatorAt < 0) return Number(entry);
  const whole = entry.slice(0, separatorAt) || "0";
  const fraction = entry.slice(separatorAt + 1).padEnd(2, "0");
  return Number(whole) * 100 + Number(fraction);
}

/** The keypad entry that shows `cents` (to start editing an existing amount). */
export function centsToEntry(cents: number | null | undefined): AmountEntry {
  if (!cents || cents < 0) return "";
  return String(Math.trunc(cents));
}

/**
 * Typed or pasted text → integer cents, or null when it can't be read unambiguously.
 * "1 017,50" / "1017,5" / "1,017.50" / "$12" / "12 $" / "(12.00)" / "-12".
 */
export function parseAmountInput(text: string, locale: MobileLocale): number | null {
  let value = text.trim();
  if (!value) return null;
  let negative = false;
  if (/^\(.*\)$/.test(value)) {
    negative = true;
    value = value.slice(1, -1);
  }
  value = value.replace(/[−–]/g, "-").replace(/\$|CAD|[\s  ']/gi, "");
  if (value.startsWith("-")) {
    negative = !negative;
    value = value.slice(1);
  }
  if (!/^[\d.,]+$/.test(value) || !/\d/.test(value)) return null;
  const lastDot = value.lastIndexOf(".");
  const lastComma = value.lastIndexOf(",");
  let decimalMark: "." | "," | null = null;
  if (lastDot >= 0 && lastComma >= 0) decimalMark = lastDot > lastComma ? "." : ",";
  else if (lastDot >= 0 || lastComma >= 0) {
    const mark = lastDot >= 0 ? "." : ",";
    const count = value.split(mark).length - 1;
    const after = value.length - value.lastIndexOf(mark) - 1;
    // A lone "," + 3 digits groups thousands in en-CA ("1,017"); in fr-CA "," is the decimal mark.
    const groups = mark === "," && locale === "en-CA" && after === 3;
    decimalMark = count > 1 || groups ? null : mark;
  }
  let whole = value;
  let fraction = "";
  if (decimalMark) {
    const at = value.lastIndexOf(decimalMark);
    whole = value.slice(0, at);
    fraction = value.slice(at + 1);
  }
  const groupMark = decimalMark === "." ? "," : decimalMark === "," ? "." : /[.,]/.exec(whole)?.[0];
  if (groupMark && whole.includes(groupMark)) {
    const parts = whole.split(groupMark);
    if (!/^\d{1,3}$/.test(parts[0] ?? "") || !parts.slice(1).every((p) => /^\d{3}$/.test(p)))
      return null;
    whole = parts.join("");
  }
  if (/[.,]/.test(whole) || /[.,]/.test(fraction) || fraction.length > 2) return null;
  if (whole.replace(/^0+/, "").length > MAX_AMOUNT_DIGITS - 2) return null;
  const cents = Number(whole || "0") * 100 + Number(fraction.padEnd(2, "0"));
  return negative && cents ? -cents : cents;
}
