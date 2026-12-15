/**
 * Whole numbers in words for screen readers (Y-01-T11): English ("one thousand seventeen") and
 * French (traditional spelling: "mille dix-sept", "quatre-vingts", "deux cent mille").
 * Number words are grammar, not catalogue strings; the surrounding message ("{n} dollars") is.
 */
import type { MobileLocale } from "@/i18n";

const EN_SMALL = [
  "zero",
  "one",
  "two",
  "three",
  "four",
  "five",
  "six",
  "seven",
  "eight",
  "nine",
  "ten",
  "eleven",
  "twelve",
  "thirteen",
  "fourteen",
  "fifteen",
  "sixteen",
  "seventeen",
  "eighteen",
  "nineteen",
];
const EN_TENS = [
  "",
  "",
  "twenty",
  "thirty",
  "forty",
  "fifty",
  "sixty",
  "seventy",
  "eighty",
  "ninety",
];
const EN_SCALES = ["", "thousand", "million", "billion", "trillion", "quadrillion"];

function enBelowThousand(n: number): string {
  const parts: string[] = [];
  const hundreds = Math.floor(n / 100);
  const rest = n % 100;
  if (hundreds) parts.push(`${EN_SMALL[hundreds]} hundred`);
  if (rest) {
    if (rest < 20) parts.push(EN_SMALL[rest]!);
    else {
      const unit = rest % 10;
      parts.push(
        unit ? `${EN_TENS[Math.floor(rest / 10)]}-${EN_SMALL[unit]}` : EN_TENS[rest / 10]!,
      );
    }
  }
  return parts.join(" ");
}

const FR_SMALL = [
  "zéro",
  "un",
  "deux",
  "trois",
  "quatre",
  "cinq",
  "six",
  "sept",
  "huit",
  "neuf",
  "dix",
  "onze",
  "douze",
  "treize",
  "quatorze",
  "quinze",
  "seize",
  "dix-sept",
  "dix-huit",
  "dix-neuf",
];
const FR_TENS = [
  "",
  "",
  "vingt",
  "trente",
  "quarante",
  "cinquante",
  "soixante",
  "soixante",
  "quatre-vingt",
  "quatre-vingt",
];

function frBelowHundred(n: number, final: boolean): string {
  if (n < 20) return FR_SMALL[n]!;
  const tens = Math.floor(n / 10);
  let unit = n % 10;
  if (tens === 7 || tens === 9) unit += 10; // soixante-dix…, quatre-vingt-dix…
  const base = FR_TENS[tens]!;
  if (unit === 0) return tens === 8 && final ? "quatre-vingts" : base;
  if (unit === 1 && tens < 8) return `${base} et un`;
  if (unit === 11 && tens === 7) return `${base} et onze`;
  return `${base}-${FR_SMALL[unit]}`;
}

/** `final`: nothing follows except a noun (dollars, millions) → "quatre-vingts", "deux cents". */
function frBelowThousand(n: number, final: boolean): string {
  const hundreds = Math.floor(n / 100);
  const rest = n % 100;
  const parts: string[] = [];
  if (hundreds) {
    const plural = hundreds > 1 && rest === 0 && final;
    parts.push(hundreds === 1 ? "cent" : `${FR_SMALL[hundreds]} ${plural ? "cents" : "cent"}`);
  }
  if (rest) parts.push(frBelowHundred(rest, final));
  return parts.join(" ");
}

function groups(value: bigint): number[] {
  const out: number[] = [];
  let rest = value;
  do {
    out.push(Number(rest % 1000n));
    rest /= 1000n;
  } while (rest > 0n);
  return out; // least significant first
}

/** A non-negative whole number in words. */
export function numberWords(value: number | bigint, locale: MobileLocale): string {
  const n = BigInt(value);
  if (n < 0n) throw new RangeError("numberWords takes a non-negative number");
  if (n === 0n) return locale === "fr-CA" ? "zéro" : "zero";
  const chunks = groups(n);
  if (chunks.length > EN_SCALES.length) throw new RangeError("Number too large to spell");
  const parts: string[] = [];
  for (let i = chunks.length - 1; i >= 0; i -= 1) {
    const chunk = chunks[i]!;
    if (!chunk) continue;
    if (locale === "fr-CA") {
      if (i === 0) parts.push(frBelowThousand(chunk, true));
      else if (i === 1)
        parts.push(chunk === 1 ? "mille" : `${frBelowThousand(chunk, false)} mille`);
      else {
        const noun = ["", "", "million", "milliard", "billion", "billiard"][i]!;
        parts.push(`${frBelowThousand(chunk, true)} ${noun}${chunk > 1 ? "s" : ""}`);
      }
    } else {
      parts.push(i ? `${enBelowThousand(chunk)} ${EN_SCALES[i]}` : enBelowThousand(chunk));
    }
  }
  return parts.join(" ");
}
