/**
 * Forgiving SIN input (Phase 3 UX principle 5, M-01-T14): typing formats as `123 456 789`; the
 * CRA check digit (Luhn) is checked as soon as nine digits are there. The server checks again
 * (numo9.people.sin) along with the temporary-SIN expiry and uniqueness.
 */
export function sinDigits(text: string): string {
  return text.replace(/\D/g, "").slice(0, 9);
}

export function formatSinInput(text: string): string {
  const digits = sinDigits(text);
  return [digits.slice(0, 3), digits.slice(3, 6), digits.slice(6, 9)].filter(Boolean).join(" ");
}

export function luhnValid(digits: string): boolean {
  if (!/^\d+$/.test(digits)) return false;
  let total = 0;
  [...digits].reverse().forEach((char, index) => {
    let value = Number(char);
    if (index % 2 === 1) {
      value *= 2;
      if (value > 9) value -= 9;
    }
    total += value;
  });
  return total % 10 === 0;
}

export type SinCheck = "empty" | "incomplete" | "invalid" | "valid";

export function checkSin(text: string): SinCheck {
  const digits = sinDigits(text);
  if (!digits) return "empty";
  if (digits.length < 9) return "incomplete";
  return luhnValid(digits) && digits !== "000000000" ? "valid" : "invalid";
}

export function isTemporarySin(text: string): boolean {
  return sinDigits(text).startsWith("9");
}
