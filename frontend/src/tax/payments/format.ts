/** Money and date formats of the tax-payment screens (the locale's; CAD). */
export function formatMoney(locale: string, value: string | number): string {
  return new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" }).format(
    Number(value),
  );
}

/** `2026-10-31` → "October 31, 2026" (calendar dates: no time zone shift). */
export function formatDay(locale: string, value: string): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "long", timeZone: "UTC" }).format(
    new Date(`${value.slice(0, 10)}T00:00:00Z`),
  );
}

/** A moment (ISO date-time) in the person's time zone: "Oct 20, 2026, 11:00 a.m.". */
export function formatMoment(locale: string, value: string): string {
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(
    new Date(value),
  );
}

/** The agency's short name for buttons: "CRA" / "Revenu Québec" ("l’ARC" in French). */
export function agencyShort(agency: "cra" | "rq", locale = "en-CA"): string {
  if (agency === "rq") return "Revenu Québec";
  return locale.toLowerCase().startsWith("fr") ? "l’ARC" : "CRA";
}
