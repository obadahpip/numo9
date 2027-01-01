"use client";

import { PRODUCT_TONES, RollingText, Rosette, useGlide, type Tone } from "@numo9/ui/craft";
import Link from "next/link";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import type { CataloguePackage, Founding, Interval } from "../catalogue/types";
import { WEB_ICON_NAMES, WebIcon, type WebIconName } from "../icons";
import { siteButton } from "../button";
import { pricingMessages as m } from "./messages";
import { price, trialHref, yearlySavingPercent } from "./money";
import { Recommender } from "./Recommender";

const iconOf = (code: string): WebIconName =>
  (WEB_ICON_NAMES as string[]).includes(code) ? (code as WebIconName) : "check";

/** A package of one product wears its tone; one with several wears the brand's. */
const toneOf = (pkg: CataloguePackage): Tone =>
  (pkg.products.length === 1 && PRODUCT_TONES[pkg.products[0]!.code]) || "sun";

/**
 * Package cards with the monthly / yearly toggle (Q-01-T11, Z-03). Desktop: cards side by side.
 * Phones: a sticky package selector above stacked cards (jump links to each card). A suggested
 * package (recommender, Q-01-T13) is highlighted. The toggle's pill glides, and the prices roll to
 * their new value instead of being swapped.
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
  const { list, pill } = useGlide<HTMLDivElement>({ watch: interval });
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
          <div ref={list} data-tone="sun" className="relative flex rounded-2xl bg-tone-tint p-1.5">
            <span ref={pill} aria-hidden="true" className="n9-glide rounded-md bg-web-sun" />
            {options.map((option) => (
              <label
                key={option.value}
                data-glide={interval === option.value ? "on" : undefined}
                className="relative inline-flex min-h-12 min-w-36 cursor-pointer items-center justify-center rounded-md px-5 text-lg font-semibold has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-web-focus"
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
      <p className="mt-3 text-center text-web-text-muted">{fm(m.beforeTax)}</p>

      {packages.length > 1 ? (
        <nav
          aria-label={fm(m.packagesNav)}
          className="sticky top-[var(--n9-site-header)] z-20 mx-[calc(var(--n9-site-gutter)*-1)] mt-6 border-y border-web-rule bg-web-paper/95 px-[var(--n9-site-gutter)] py-2 backdrop-blur md:hidden"
        >
          <ul className="flex gap-2 overflow-x-auto">
            {packages.map((pkg) => (
              <li key={pkg.code} className="shrink-0">
                <a
                  href={`#package-${pkg.code}`}
                  className={`inline-flex min-h-11 items-center rounded-md px-4 font-semibold ${pkg.code === suggested ? "bg-web-sun text-web-text-on-sun" : "bg-web-sun-soft"}`}
                >
                  {pkg.name}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      ) : null}

      <ul
        className={`mt-8 grid gap-5 md:grid-cols-2 ${packages.length >= 3 ? "lg:grid-cols-3" : ""}`}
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
              data-tone={toneOf(pkg)}
              className={`relative isolate flex scroll-mt-36 flex-col rounded-web-card p-6 transition-[background-color,box-shadow] duration-300 md:p-8 ${isSuggested ? "bg-tone-note inset-ring-3 inset-ring-web-text" : "bg-tone-tint"}`}
            >
              <span
                aria-hidden="true"
                className="absolute inset-0 -z-1 overflow-clip rounded-web-card"
              >
                <Rosette className="-end-28 -top-28 size-76 opacity-60" />
              </span>
              <div className="flex flex-wrap items-start justify-between gap-x-3 gap-y-2">
                <h3 className="site-title text-3xl">{pkg.name}</h3>
                {showFounding ? (
                  <span className="rounded-[9px] bg-web-sun px-2.5 py-1 text-sm font-semibold text-web-text-on-sun">
                    {fm(m.founding)}
                  </span>
                ) : null}
              </div>
              {pkg.description ? <p className="mt-2">{pkg.description}</p> : null}
              <p className="mt-5 min-h-16" aria-live="polite">
                {current ? (
                  <>
                    <RollingText
                      value={price(current.amount_cents, locale)}
                      textProps={{ "data-testid": "package-price" }}
                      className="figure text-5xl"
                    />{" "}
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
              <p className="mt-6 font-semibold">{fm(m.includes)}</p>
              <ul className="mt-3 grid gap-2">
                {pkg.products.map((product) => (
                  <li
                    key={product.code}
                    data-tone={PRODUCT_TONES[product.code]}
                    className="flex items-center gap-3"
                  >
                    <span
                      aria-hidden="true"
                      className="grid size-9 place-items-center rounded-[9px] bg-tone-note text-tone-ink"
                    >
                      <WebIcon name={iconOf(product.code)} size={20} />
                    </span>
                    {product.name}
                  </li>
                ))}
              </ul>
              {pkg.free_products.length ? (
                <p className="mt-4 text-sm text-web-text-muted">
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
              <div className="mt-auto grid gap-2.5 pt-7">
                <Link
                  href={trialHref(
                    trialBase,
                    pkg.code,
                    current ? interval : interval === "month" ? "year" : "month",
                  )}
                  aria-label={fm(m.startTrialWith, { package: pkg.name })}
                  data-cta="pricing_trial"
                  className={siteButton()}
                >
                  {fm(m.startTrial)}
                </Link>
                {current ? (
                  <Link
                    href={trialHref(trialBase, pkg.code, interval, true)}
                    aria-label={fm(m.subscribeTo, { package: pkg.name })}
                    data-cta="pricing_subscribe"
                    className={siteButton("secondary")}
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
