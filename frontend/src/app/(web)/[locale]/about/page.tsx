import "@/web/content/register";

import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { companyMessages as m } from "@/web/company/messages";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { homeMessages } from "@/web/home/messages";
import { isWebSegment, webPath, type WebSegment } from "@/web/locale";
import { ProductTiles } from "@/web/products/ProductTiles";
import { webAlternates } from "@/web/seo/alternates";
import { ButtonLink, CtaBand, PageHero, Section, SectionTitle } from "@/web/ui";

async function load(params: Promise<{ locale: string }>) {
  const { locale } = await params;
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  return { segment, page: await contentSource().page(segment, "about") };
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  return {
    title: page?.meta_title || fm(m.aboutTitle),
    description: page?.meta_description || fm(m.aboutLead),
    alternates: webAlternates(segment, "/about"),
  };
}

/**
 * About (Q-01-T19): the CMS page `about` in the page's language under the page's own h1 (its
 * first block is not a hero), or the catalogue's short About with the products and the
 * accountants' offer when the CMS has none.
 */
export default async function AboutPage({ params }: { params: Promise<{ locale: string }> }) {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  const startsWithHero = page?.blocks[0]?.type === "hero";
  return (
    <main id="main" tabIndex={-1} className="outline-none" data-source={page ? "cms" : "fallback"}>
      {startsWithHero ? null : (
        <PageHero
          id="about-heading"
          testId="about-hero"
          tone="sun"
          title={page?.title ?? fm(m.aboutTitle)}
          lead={page ? null : fm(m.aboutLead)}
        />
      )}
      {page ? (
        <CmsSections page={page} fm={fm} path={webPath(segment, "/about")} />
      ) : (
        <>
          <Section labelledBy="about-products">
            <SectionTitle id="about-products">{fm(homeMessages.productsTitle)}</SectionTitle>
            <ProductTiles segment={segment} fm={fm} className="md:grid-cols-2 xl:grid-cols-5" />
          </Section>
          <CtaBand
            id="about-accountants"
            title={fm(homeMessages.accountantTitle)}
            body={fm(homeMessages.accountantBody)}
            action={
              <ButtonLink href={webPath(segment, "/accountants")} cta="about_accountants">
                {fm(homeMessages.accountantCta)}
              </ButtonLink>
            }
          />
        </>
      )}
    </main>
  );
}
