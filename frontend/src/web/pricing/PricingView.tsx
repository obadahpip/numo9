"use client";

import Link from "next/link";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import type { CataloguePackage, Founding, Interval } from "../catalogue/types";
import { WebIcon } from "../icons";
import { pricingMessages as m } from "./messages";
import { price, trialHref, yearlySavingPercent } from "./money";
import { Recommender } from "./Recommender";

/**
 * Package cards with the monthly / yearly toggle (Q-01-T11). Desktop: cards side by side.
 * Phones: a sticky package selector above stacked cards (jump links to each card). A suggested
 * package (recommender, Q-01-T13) is highlighted.
 */
export function PricingView({
  packages,
  founding,
  locale,
  trialBase,
  recommender = false,
  productNames = {},
}: {
  packages: CataloguePackage[];
  founding: Founding;
  locale: AppLocale;
  trialBase: string;
  recommender?: boolean;
  productNames?: Record<string, string>;
}) {
  const fm = useFormatMessage();
  const [suggested, setSuggested] = useState<string | null>(null);
  const hasYearly = packages.some((p) => p.prices.year);
  const hasMonthly = packages.some((p) => p.prices.month);
  const [interval, setInterval] = useState<Interval>(hasMonthly ? "month" : "year");
  if (packages.length === 0) {
    return <p className="mt-10 text-lg">{fm(m.noPackages)}</p>;
  }
  const options: { value: Interval; label: string }[] = [
    { value: "month", label: fm(m.monthly) },
    { value: "year", label: fm(m.yearly) },
  ];
  const listFormat = new Intl.ListFormat(locale, { style: "long", type: "conjunction" });
  return (
    <div className="mt-10">
      {recommender ? (
        <div className="mb-10">
          <Recommender
            packages={packages}
            productNames={productNames}
            locale={locale}
            onSuggest={setSuggested}
          />
        </div>
      ) : null}
      {hasYearly && hasMonthly ? (
        <fieldset className="mx-auto w-fit">
          <legend className="sr-only">{fm(m.billing)}</legend>
          <div className="flex rounded-full border border-web-rule bg-web-mist p-1">
            {options.map((option) => (
              <label
                key={option.value}
                className={`relative inline-flex min-h-11 min-w-32 cursor-pointer items-center justify-center rounded-full px-5 font-semibold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-web-focus ${interval === option.value ? "bg-web-ink text-web-text-on-ink" : "text-web-text"}`}
              >
                <input
                  type="radio"
                  name="billing-interval"
                  value={option.value}
                  checked={interval === option.value}
                  onChange={() => setInterval(option.value)}
                  className="sr-only"
                />
                {option.label}
              </label>
            ))}
          </div>
        </fieldset>
      ) : null}
      <p className="mt-3 text-center text-sm text-web-text-muted">{fm(m.beforeTax)}</p>

      {packages.length > 1 ? (
        <nav
          aria-label={fm(m.packagesNav)}
          className="sticky top-0 z-20 -mx-5 mt-6 border-y border-web-rule bg-web-paper/95 px-5 py-2 backdrop-blur md:hidden"
        >
          <ul className="flex gap-2 overflow-x-auto">
            {packages.map((pkg) => (
              <li key={pkg.code} className="shrink-0">
                <a
                  href={`#package-${pkg.code}`}
                  className={`inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-bold focus-visible:outline-2 focus-visible:outline-web-focus ${pkg.code === suggested ? "border-web-sun bg-web-sun text-web-text-on-sun" : "border-web-rule bg-web-mist"}`}
                >
                  {pkg.name}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}

      <ul
        className={`mt-8 grid gap-6 md:grid-cols-2 ${packages.length >= 3 ? "lg:grid-cols-3" : ""}`}
      >
        {packages.map((pkg) => {
          const current = pkg.prices[interval];
          const saving = interval === "year" ? yearlySavingPercent(pkg) : null;
          const isSuggested = pkg.code === suggested;
          const showFounding = pkg.founding_eligible && !founding.complete;
          return (
            <li
              key={pkg.code}
              id={`package-${pkg.code}`}
              data-testid="package-card"
              data-package={pkg.code}
              data-suggested={isSuggested ? "true" : undefined}
              className={`relative flex scroll-mt-20 flex-col rounded-web-card p-6 md:p-7 ${isSuggested ? "border-2 border-web-text bg-web-sun-soft" : "border border-web-rule bg-web-paper"}`}
            >
              <div className="flex items-start justify-between gap-3">
                <h3 className="text-2xl font-extrabold">{pkg.name}</h3>
                {showFounding ? (
                  <span className="rounded-full bg-web-sun px-3 py-1 text-xs font-bold text-web-text-on-sun">
                    {fm(m.founding)}
                  </span>
                ) : null}
              </div>
              {pkg.description ? (
                <p className="mt-2 text-sm text-web-text-muted">{pkg.description}</p>
              ) : null}
              <p className="mt-5 min-h-16" aria-live="polite">
                {current ? (
                  <>
                    <span className="text-4xl font-extrabold" data-testid="package-price">
                      {price(current.amount_cents, locale)}
                    </span>{" "}
                    <span className="text-web-text-muted">
                      {fm(interval === "month" ? m.perMonth : m.perYear)}
                    </span>
                  </>
                ) : (
                  <span className="text-lg font-semibold text-web-text-muted">
                    {fm(interval === "year" ? m.notYearly : m.notMonthly)}
                  </span>
                )}
              </p>
              {saving !== null ? (
                <p className="text-sm font-semibold text-fg-success">
                  {fm(m.save, {
                    percent: new Intl.NumberFormat(locale, { style: "percent" }).format(
                      saving / 100,
                    ),
                  })}
                </p>
              ) : null}
              {current?.next ? (
                <p className="mt-1 text-sm text-web-text-muted">
                  {fm(m.nextPrice, {
                    date: new Intl.DateTimeFormat(locale, {
                      dateStyle: "long",
                      timeZone: "UTC",
                    }).format(new Date(`${current.next.effective_from}T00:00:00Z`)),
                    price: price(current.next.amount_cents, locale),
                  })}
                </p>
              ) : null}
              <p className="mt-5 text-sm font-bold">{fm(m.includes)}</p>
              <ul className="mt-2 grid gap-2">
                {pkg.products.map((product) => (
                  <li key={product.code} className="flex items-center gap-2">
                    <WebIcon name="check" size={18} />
                    {product.name}
                  </li>
                ))}
              </ul>
              {pkg.free_products.length ? (
                <p className="mt-3 text-sm text-web-text-muted">
                  {fm(m.free, {
                    products: listFormat.format(pkg.free_products.map((p) => p.name)),
                  })}
                </p>
              ) : null}
              <p className="mt-1 text-sm text-web-text-muted">
                {pkg.limits.max_org_users === null
                  ? fm(m.unlimitedUsers)
                  : fm(m.users, { count: pkg.limits.max_org_users })}
              </p>
              <div className="mt-auto grid gap-2 pt-6">
                <Link
                  href={trialHref(
                    trialBase,
                    pkg.code,
                    current ? interval : interval === "month" ? "year" : "month",
                  )}
                  aria-label={fm(m.startTrialWith, { package: pkg.name })}
                  data-cta="pricing_trial"
                  className="inline-flex min-h-12 items-center justify-center rounded-[10px] bg-web-sun px-5 font-bold text-web-text-on-sun hover:bg-web-sun-hover focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
                >
                  {fm(m.startTrial)}
                </Link>
                {current ? (
                  <Link
                    href={trialHref(trialBase, pkg.code, interval, true)}
                    aria-label={fm(m.subscribeTo, { package: pkg.name })}
                    data-cta="pricing_subscribe"
                    className="inline-flex min-h-12 items-center justify-center rounded-[10px] border-2 border-web-text px-5 font-bold hover:bg-web-mist focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
                  >
                    {fm(m.subscribe)}
                  </Link>
                ) : null}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
