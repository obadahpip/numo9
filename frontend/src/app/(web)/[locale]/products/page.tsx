import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { isWebSegment, webPath } from "@/web/locale";
import { productMessages as m } from "@/web/products/messages";
import { ProductTiles } from "@/web/products/ProductTiles";
import { ButtonLink, CtaBand, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return {
    title: fm(m.overviewTitle),
    description: fm(m.overviewLead),
    alternates: webAlternates(segment, "/products"),
  };
}

/** Products overview (the mega-nav's "All products", Q-01-T10): the five product tiles. */
export default async function ProductsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <Section labelledBy="products-heading" testId="products-overview">
        <h1
          id="products-heading"
          className="max-w-4xl text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.overviewHeading)}
        </h1>
        <p className="mt-6 max-w-2xl text-web-lead text-web-text-muted">{fm(m.overviewLead)}</p>
        <ProductTiles segment={segment} fm={fm} />
      </Section>
      <CtaBand
        id="products-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={webPath(segment, "/start/trial")} kind="inkOnSun" cta="products_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
