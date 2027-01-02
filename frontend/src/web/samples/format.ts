/** Figures and dates of the sample papers, in the language of the page. */
export interface SampleFormats {
  /** `$8,588.00` / `8 588,00 $` */
  cad: (value: number) => string;
  /** `13,310.00` / `13 310,00` */
  number: (value: number) => string;
  /** Whole units: `410` */
  count: (value: number) => string;
  /** `6.99%` / `6,99 %` */
  percent: (value: number) => string;
  /** `Jan 22` / `22 janv.` from `YYYY-MM-DD` */
  day: (iso: string) => string;
  /** `Oct 1 – Dec 31, 2026` / `1 oct. – 31 déc. 2026` */
  range: (from: string, to: string) => string;
}

const utc = (iso: string) => new Date(`${iso}T00:00:00Z`);

/**
 * Servers and browsers carry different ICU versions, which disagree on thin and no-break spaces:
 * one kind for figures, one for dates, so the page reads the same before and after hydration.
 */
const figure = (text: string) => text.replace(/\s/g, "\u00a0");
const date = (text: string) => text.replace(/\s/g, " ");

export function sampleFormats(locale: string): SampleFormats {
  const cad = new Intl.NumberFormat(locale, { style: "currency", currency: "CAD" });
  const number = new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const count = new Intl.NumberFormat(locale);
  const percent = new Intl.NumberFormat(locale, { style: "percent", maximumFractionDigits: 2 });
  const day = new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", timeZone: "UTC" });
  const range = new Intl.DateTimeFormat(locale, {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
  return {
    cad: (value) => figure(cad.format(value)),
    number: (value) => figure(number.format(value)),
    count: (value) => figure(count.format(value)),
    percent: (value) => figure(percent.format(value)),
    day: (iso) => date(day.format(utc(iso))),
    range: (from, to) => date(range.formatRange(utc(from), utc(to))),
  };
}
