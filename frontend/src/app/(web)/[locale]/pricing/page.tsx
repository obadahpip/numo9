import type { Metadata } from "next";

import { defineMessages } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";
import { getFormatMessage } from "@/i18n/server";
import { money } from "@/packages/money";
import { loadCatalogue } from "@/web/catalogue/load";
import { PricesAsOf } from "@/web/catalogue/PricesAsOf";
import { isWebSegment, WEB_LOCALES } from "@/web/locale";

const messages = defineMessages({
  title: {
    id: "web.pricing.title",
    defaultMessage: "Packages and prices",
    description: "Pricing page heading and browser tab title",
  },
  perMonth: {
    id: "web.pricing.perMonth",
    defaultMessage: "{price} per month",
    description: "Monthly price of a package; {price} is formatted money",
  },
  beforeTax: {
    id: "web.pricing.beforeTax",
    defaultMessage: "Prices in Canadian dollars, before GST/HST.",
    description: "Note under prices: amounts exclude sales tax",
  },
  noPackages: {
    id: "web.pricing.noPackages",
    defaultMessage: "Packages are being finalised. Contact us for current prices.",
    description: "Pricing page when the catalogue has no package for sale",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(messages.title) };
}

/** Packages & Pricing (Q-01-T07: live catalogue or dated snapshot; the full page is Q-01-T11). */
export default async function PricingPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale: segment } = await params;
  const web = isWebSegment(segment) ? segment : "en";
  const locale: AppLocale = WEB_LOCALES[web];
  const [fm, { catalogue, source }] = await Promise.all([getFormatMessage(), loadCatalogue(web)]);
  return (
    <main id="main" className="mx-auto w-full max-w-web-container px-5 py-16">
      <h1 className="text-web-display-sm font-extrabold md:text-web-display-lg">
        {fm(messages.title)}
      </h1>
      <div className="mt-6">
        <PricesAsOf source={source} asOf={catalogue.as_of} locale={locale} fm={fm} />
      </div>
      {catalogue.packages.length === 0 ? (
        <p className="mt-6">{fm(messages.noPackages)}</p>
      ) : (
        <ul className="mt-6 grid gap-4 md:grid-cols-3">
          {catalogue.packages.map((pkg) => (
            <li key={pkg.code} className="rounded-web-card border border-web-rule p-6">
              <h2 className="text-xl font-bold">{pkg.name}</h2>
              {pkg.prices.month ? (
                <p className="mt-2">
                  {fm(messages.perMonth, { price: money(pkg.prices.month.amount_cents, locale) })}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      <p className="mt-6 text-sm text-web-text-muted">{fm(messages.beforeTax)}</p>
    </main>
  );
}
