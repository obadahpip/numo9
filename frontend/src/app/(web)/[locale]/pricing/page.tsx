import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { loadCatalogue } from "@/web/catalogue/load";
import { PricesAsOf } from "@/web/catalogue/PricesAsOf";
import { FoundingCounter } from "@/web/founding/FoundingCounter";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { Faq } from "@/web/pricing/Faq";
import { FeatureMatrix } from "@/web/pricing/FeatureMatrix";
import { pricingMessages as m } from "@/web/pricing/messages";
import { PricingView } from "@/web/pricing/PricingView";
import { Eyebrow, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { breadcrumbList, faqPage, softwareApplication } from "@/web/seo/jsonld";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return {
    title: fm(m.title),
    description: fm(m.lead),
    alternates: webAlternates(segment, "/pricing"),
  };
}

/**
 * Packages & Pricing (Q-01-T11): live packages and prices (U-02) with the monthly / yearly
 * toggle, the founding counter (U-08, Q-01-T12), package cards (stacked with a sticky selector on
 * phones) with the package recommender (Q-01-T13), the full feature matrix = the in-app matrix (gap-61), the GST/HST note and the FAQ.
 * When the catalogue API is unreachable: the build-time snapshot with "Prices as of" (Q-01-T07).
 */
export default async function PricingPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale: raw } = await params;
  const segment = isWebSegment(raw) ? raw : "en";
  const locale = WEB_LOCALES[segment];
  const [fm, { catalogue, source }] = await Promise.all([
    getFormatMessage(),
    loadCatalogue(segment),
  ]);
  const total = new Intl.NumberFormat(locale).format(catalogue.founding.total);
  const faq = [
    { question: fm(m.faqTaxQ), answer: fm(m.faqTaxA) },
    { question: fm(m.faqSwitchQ), answer: fm(m.faqSwitchA) },
    { question: fm(m.faqTrialQ), answer: fm(m.faqTrialA) },
    { question: fm(m.faqAccountantsQ), answer: fm(m.faqAccountantsA) },
    { question: fm(m.faqFoundingQ), answer: fm(m.faqFoundingA, { total }) },
  ];
  const pricingPath = webPath(segment, "/pricing");
  const structured = [
    softwareApplication({
      catalogue,
      path: pricingPath,
      description: fm(m.lead),
      language: locale,
    }),
    faqPage(faq, locale),
    breadcrumbList([
      { name: "Numo9", path: webPath(segment, "/") },
      { name: fm(m.title), path: pricingPath },
    ]),
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={structured} />
      <Section surface="mist" labelledBy="pricing-title" className="lg:pb-16">
        <Eyebrow>{fm(m.eyebrow)}</Eyebrow>
        <h1
          id="pricing-title"
          className="mt-3 text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.title)}
        </h1>
        <p className="mt-4 max-w-2xl text-web-lead text-web-text-muted">{fm(m.lead)}</p>
        <div className="mt-6">
          <FoundingCounter
            variant="pill"
            initial={catalogue.founding}
            locale={locale}
            pricingHref={webPath(segment, "/pricing")}
          />
        </div>
      </Section>
      <Section labelledBy="pricing-packages" className="lg:pt-12">
        <h2 id="pricing-packages" className="sr-only">
          {fm(m.packagesHeading)}
        </h2>
        <PricesAsOf source={source} asOf={catalogue.as_of} locale={locale} fm={fm} />
        <PricingView
          packages={catalogue.packages}
          founding={catalogue.founding}
          locale={locale}
          trialBase={webPath(segment, "/start/trial")}
          recommender
          productNames={Object.fromEntries(catalogue.products.map((p) => [p.code, p.name]))}
        />
      </Section>
      <Section surface="mist" labelledBy="pricing-matrix">
        <h2
          id="pricing-matrix"
          className="text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {fm(m.matrixTitle)}
        </h2>
        <p className="mt-3 max-w-2xl text-lg text-web-text-muted">{fm(m.matrixLead)}</p>
        {/* Phones: the matrix scrolls sideways in its own box (long package names, +30 % French). */}
        <div className="mt-8 overflow-x-auto lg:overflow-visible">
          <FeatureMatrix matrix={catalogue.feature_matrix} />
        </div>
        <p className="mt-4 text-sm text-web-text-muted">{fm(m.beforeTax)}</p>
      </Section>
      <Section labelledBy="pricing-faq">
        <Faq id="pricing-faq" title={fm(m.faqTitle)} items={faq} />
      </Section>
    </main>
  );
}
