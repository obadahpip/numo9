import { PRODUCT_TONES, Rosette } from "@numo9/ui/server-safe";
import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { loadCatalogue } from "@/web/catalogue/load";
import { contactEmail } from "@/web/company/contactEmail";
import { contentSource } from "@/web/content";
import { FoundingBand } from "@/web/founding/FoundingBand";
import { HowItWorks } from "@/web/home/HowItWorks";
import { homeMessages as m } from "@/web/home/messages";
import { ProductStrip } from "@/web/home/ProductStrip";
import { startMessages } from "@/web/home/startMessages";
import { StartTrial } from "@/web/home/StartTrial";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { ClientsPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { organization, softwareApplication } from "@/web/seo/jsonld";
import { ButtonLink, RisingTitle, Section, SectionTitle } from "@/web/ui";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return { description: fm(m.heroLead), alternates: webAlternates(segment, "/") };
}

/**
 * Website home (Q-01-T09, Z-03): the promise with its two ways in, the five products as five notes
 * that open in place, four answers on a stage, the accountants' band, genuine testimonials only
 * (none yet → no section), and the trial beside the thousand founding places (U-08 through the
 * public catalogue). Copy: message catalogue (`web.home.*`); CMS later through the content seam.
 */
export default async function WebHomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale: raw } = await params;
  const segment = isWebSegment(raw) ? raw : "en";
  const locale = WEB_LOCALES[segment];
  const [fm, { catalogue }, testimonials] = await Promise.all([
    getFormatMessage(),
    loadCatalogue(segment),
    contentSource().testimonials(segment),
  ]);
  const trial = webPath(segment, "/start/trial");
  const structured = [
    organization({ email: contactEmail(), language: locale }),
    softwareApplication({
      catalogue,
      path: webPath(segment, "/pricing"),
      description: fm(m.heroLead),
      language: locale,
    }),
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={structured} />
      <div data-tone="sun" className="n9-site-hero n9-home-hero">
        <section aria-labelledby="home-hero" data-testid="home-hero" className="n9-site-in">
          <h1
            id="home-hero"
            className="site-title pt-[clamp(2rem,4.2vw,3.75rem)] text-[clamp(2.625rem,6.1vw,5.5rem)] leading-[0.99]"
          >
            <RisingTitle text={fm(m.heroTitle)} />
          </h1>
          <div className="flex flex-wrap items-start justify-between gap-x-16 gap-y-6 pt-7">
            <p className="max-w-[35rem] flex-[1_1_26rem] text-web-lead text-pretty">
              {fm(m.heroLead)}
            </p>
            <div className="n9-home-start">
              <StartTrial trialHref={trial} demoHref={webPath(segment, "/demo")} />
              <ul className="mt-3.5 flex flex-wrap gap-x-5 gap-y-1 text-[0.9375rem]">
                {[m.factTrial, m.factCard, m.factAccountants].map((fact) => (
                  <li key={fact.id}>{fm(fact)}</li>
                ))}
              </ul>
            </div>
          </div>
        </section>

        <div data-testid="home-products" className="n9-site-in pt-11">
          <div className="flex flex-wrap items-baseline gap-x-7 gap-y-1 pb-4.5">
            <h2 id="home-products" className="site-title text-2xl">
              {fm(m.productsTitle)}
            </h2>
            <p className="max-w-[46rem] text-lg text-web-text-muted">{fm(m.productsLead)}</p>
          </div>
          <ProductStrip segment={segment} labelledBy="home-products" fm={fm} />
        </div>
      </div>

      <Section labelledBy="home-why" testId="home-why">
        <SectionTitle id="home-why" className="max-w-[15ch]! xl:text-web-display-lg">
          {fm(m.whyTitle)}
        </SectionTitle>
        <HowItWorks locale={locale} />
      </Section>

      <Section surface="sun" labelledBy="home-accountants" testId="home-accountants">
        <Rosette className="-end-30 -top-80 size-[70rem]" />
        <div className="relative flex flex-wrap items-center gap-x-18 gap-y-12">
          <div className="flex-[1_1_30rem]">
            <h2
              id="home-accountants"
              className="site-title text-[clamp(2.875rem,7.3vw,6.625rem)] leading-[0.93]"
            >
              {fm(m.accountantTitle)}
            </h2>
            <p className="mt-6 mb-7 max-w-[30ch] text-[1.3125rem] leading-snug">
              {fm(m.accountantBody)}
            </p>
            <ButtonLink href={webPath(segment, "/accountants")} cta="home_accountant">
              {fm(m.accountantCta)}
            </ButtonLink>
          </div>
          <div
            aria-hidden="true"
            className="min-w-[min(21rem,100%)] flex-[0_1_29rem] rounded-[5px] bg-web-paper px-6.5 pt-6 pb-2.5 text-web-text shadow-[0_26px_50px_-24px_rgb(17_17_17/40%)]"
          >
            <ClientsPaper fm={fm} locale={locale} />
          </div>
        </div>
      </Section>

      {testimonials.length > 0 ? (
        <Section labelledBy="home-testimonials" testId="home-testimonials">
          <SectionTitle id="home-testimonials">{fm(m.testimonialsTitle)}</SectionTitle>
          <ul className="mt-8 grid gap-5 md:grid-cols-3">
            {testimonials.map((t, index) => (
              <li key={`${t.name}-${t.organisation}`}>
                <figure
                  data-tone={Object.values(PRODUCT_TONES)[index % 5]}
                  className="h-full rounded-web-card bg-tone-tint p-7 text-tone-ink"
                >
                  <blockquote className="text-xl">{t.quote}</blockquote>
                  <figcaption className="mt-4 text-base">
                    {fm(m.testimonialCaption, {
                      name: t.name,
                      role: t.role,
                      organisation: t.organisation,
                    })}
                  </figcaption>
                </figure>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}

      <FoundingBand
        founding={catalogue.founding}
        locale={locale}
        pricingHref={webPath(segment, "/pricing")}
        id="home-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={trial} cta="home_band_trial">
            {fm(startMessages.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
