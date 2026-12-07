import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { loadCatalogue } from "@/web/catalogue/load";
import { contentSource } from "@/web/content";
import { FoundingBand } from "@/web/founding/FoundingBand";
import { LedgerIllustration } from "@/web/home/LedgerIllustration";
import { homeMessages as m } from "@/web/home/messages";
import { WebIcon, type WebIconName } from "@/web/icons";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { WEB_PRODUCTS } from "@/web/nav";
import { ButtonLink, CtaBand, Eyebrow, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { organization, softwareApplication } from "@/web/seo/jsonld";
import { contactEmail } from "@/web/company/ContactFormSlot";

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
 * Website home (Q-01-T09): hero with one primary CTA (Start free trial) and one secondary (Try the
 * demo), the five product tiles, the differentiators, the accountant band, the live founding band
 * (U-08 through the public catalogue), genuine testimonials only (none yet → no section), and the
 * closing CTA band. Copy: message catalogue (`web.home.*`); CMS later through the content seam.
 */
export default async function WebHomePage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const [fm, { catalogue }, testimonials] = await Promise.all([
    getFormatMessage(),
    loadCatalogue(segment),
    contentSource().testimonials(segment),
  ]);
  const why: { icon: WebIconName; title: string; body: string }[] = [
    { icon: "tax", title: fm(m.taxTitle), body: fm(m.taxBody) },
    { icon: "revision", title: fm(m.revisionTitle), body: fm(m.revisionBody) },
    { icon: "bank", title: fm(m.bankTitle), body: fm(m.bankBody) },
    { icon: "books", title: fm(m.booksTitle), body: fm(m.booksBody) },
  ];
  const structured = [
    organization({ email: contactEmail(), language: WEB_LOCALES[segment] }),
    softwareApplication({
      catalogue,
      path: webPath(segment, "/pricing"),
      description: fm(m.heroLead),
      language: WEB_LOCALES[segment],
    }),
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={structured} />
      <Section surface="ink" labelledBy="home-hero" testId="home-hero">
        <div className="grid items-center gap-12 lg:grid-cols-[1.1fr_1fr]">
          <div>
            <Eyebrow onInk>{fm(m.eyebrow)}</Eyebrow>
            <h1
              id="home-hero"
              className="mt-4 text-web-display-sm font-extrabold md:text-web-display-lg xl:text-web-display-xl"
            >
              {fm(m.heroTitle)}
            </h1>
            <p className="mt-6 max-w-xl text-web-lead text-web-text-on-ink-muted">
              {fm(m.heroLead)}
            </p>
            <div className="mt-8 flex flex-col gap-3 md:flex-row">
              <ButtonLink href={webPath(segment, "/start/trial")} cta="home_hero_trial">
                {fm(m.startTrial)}
              </ButtonLink>
              <ButtonLink
                href={webPath(segment, "/demo")}
                kind="secondaryOnInk"
                cta="home_hero_demo"
              >
                {fm(m.tryDemo)}
              </ButtonLink>
            </div>
            <p className="mt-5 text-sm text-web-text-on-ink-muted">{fm(m.reassurance)}</p>
          </div>
          <div className="hidden lg:block">
            <LedgerIllustration />
          </div>
        </div>
      </Section>

      <Section labelledBy="home-products" testId="home-products">
        <h2
          id="home-products"
          className="text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {fm(m.productsTitle)}
        </h2>
        <p className="mt-3 max-w-2xl text-lg text-web-text-muted">{fm(m.productsLead)}</p>
        <ul className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-5">
          {WEB_PRODUCTS.map((product) => (
            <li key={product.code}>
              <Link
                href={webPath(segment, product.path)}
                className="group flex h-full flex-col rounded-web-card border border-web-rule p-6 hover:border-web-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
              >
                <span className="inline-flex size-12 items-center justify-center rounded-xl bg-web-sun-soft">
                  <WebIcon name={product.icon} />
                </span>
                <span className="mt-5 text-xl font-bold">{fm(product.name)}</span>
                <span className="mt-2 text-sm text-web-text-muted">{fm(product.line)}</span>
                <span className="mt-auto pt-5 text-sm font-semibold text-web-link group-hover:underline">
                  {fm(m.explore, { product: fm(product.name) })}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </Section>

      <Section surface="mist" labelledBy="home-why" testId="home-why">
        <h2 id="home-why" className="text-web-display-sm font-extrabold md:text-web-display-md">
          {fm(m.whyTitle)}
        </h2>
        <ul className="mt-10 grid gap-5 md:grid-cols-2">
          {why.map((item) => (
            <li
              key={item.icon}
              className="rounded-web-card border border-web-rule bg-web-paper p-7"
            >
              <WebIcon name={item.icon} size={32} />
              <h3 className="mt-5 text-xl font-bold">{item.title}</h3>
              <p className="mt-2 text-web-text-muted">{item.body}</p>
            </li>
          ))}
        </ul>
      </Section>

      <Section surface="sun" labelledBy="home-accountants" testId="home-accountants">
        <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <div>
            <p className="text-web-eyebrow font-bold tracking-[0.08em] uppercase">
              {fm(m.accountantEyebrow)}
            </p>
            <h2
              id="home-accountants"
              className="mt-3 text-web-display-sm font-extrabold md:text-web-display-lg"
            >
              {fm(m.accountantTitle)}
            </h2>
            <p className="mt-3 max-w-2xl text-lg text-web-text-on-sun-muted">
              {fm(m.accountantBody)}
            </p>
          </div>
          <ButtonLink href={webPath(segment, "/accountants")} kind="inkOnSun" cta="home_accountant">
            {fm(m.accountantCta)}
          </ButtonLink>
        </div>
      </Section>

      <FoundingBand
        founding={catalogue.founding}
        locale={WEB_LOCALES[segment]}
        pricingHref={webPath(segment, "/pricing")}
      />

      {testimonials.length > 0 ? (
        <Section labelledBy="home-testimonials" testId="home-testimonials">
          <h2 id="home-testimonials" className="text-web-display-sm font-extrabold">
            {fm(m.testimonialsTitle)}
          </h2>
          <ul className="mt-8 grid gap-5 md:grid-cols-3">
            {testimonials.map((t) => (
              <li key={`${t.name}-${t.organisation}`}>
                <figure className="h-full rounded-web-card border border-web-rule p-6">
                  <blockquote className="text-lg">{t.quote}</blockquote>
                  <figcaption className="mt-4 text-sm text-web-text-muted">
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

      <CtaBand
        id="home-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={webPath(segment, "/start/trial")} kind="inkOnSun" cta="home_band_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
