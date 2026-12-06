/** Price display helpers for the website (Q-01-T11): whole cents → `$59.00` / `59,00 $`. */
import type { AppLocale } from "@/i18n/locales";
import { money } from "@/packages/money";

import type { CataloguePackage, Interval } from "../catalogue/types";

export function price(cents: number, locale: AppLocale): string {
  return money(cents, locale);
}

/** Yearly saving versus twelve monthly payments, as a whole percent (null when none). */
export function yearlySavingPercent(pkg: CataloguePackage): number | null {
  const month = pkg.prices.month?.amount_cents;
  const year = pkg.prices.year?.amount_cents;
  if (!month || !year) return null;
  const saving = 1 - year / (month * 12);
  const percent = Math.floor(saving * 100);
  return percent >= 1 ? percent : null;
}

/** Trial / subscribe links carry the package and billing period (Q-01-T16, T17). */
export function trialHref(
  base: string,
  pkg: string,
  interval: Interval,
  subscribe = false,
): string {
  const query = new URLSearchParams({ package: pkg, interval });
  if (subscribe) query.set("intent", "subscribe");
  return `${base}?${query.toString()}`;
}
