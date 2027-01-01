import { PRODUCT_TONES, Rosette } from "@numo9/ui/server-safe";
import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { WebIcon } from "@/web/icons";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { WEB_PRODUCTS } from "@/web/nav";
import { productMessages as m } from "@/web/products/messages";
import { ProductPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { ButtonLink, CtaBand, PageHero } from "@/web/ui";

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

/**
 * Products overview (the mega-nav's "All products", Q-01-T10, Z-03): the five products as five open
 * notes, each with its paper.
 */
export default async function ProductsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <PageHero
        id="products-heading"
        tone="sun"
        title={fm(m.overviewHeading)}
        lead={fm(m.overviewLead)}
      />
      <div data-testid="products-overview" className="n9-site-in pb-8 md:-mt-4">
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
          {WEB_PRODUCTS.map((product, index) => (
            <li
              key={product.code}
              className={`flex ${index < 2 ? "xl:col-span-3" : "xl:col-span-2"} ${index === 4 ? "md:col-span-2" : ""}`}
            >
              <Link
                href={webPath(segment, product.path)}
                data-tone={PRODUCT_TONES[product.code]}
                className="n9-note-link min-h-[30rem] flex-1 p-6 md:p-8"
              >
                <Rosette />
                <WebIcon name={product.icon} size={34} className="relative" />
                <h2 className="site-title relative mt-4 text-3xl">{fm(product.name)}</h2>
                <p className="relative mt-2 max-w-[32ch] text-lg leading-snug">
                  {fm(product.line)}
                </p>
                <span className="n9-note-more relative mt-5 mb-8">
                  {fm(m.explore, { product: fm(product.name) })}
                </span>
                <span
                  aria-hidden="true"
                  className="n9-note-sheet block w-full max-w-md self-center"
                >
                  <ProductPaper code={product.code} fm={fm} locale={WEB_LOCALES[segment]} />
                </span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
      <CtaBand
        id="products-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={webPath(segment, "/start/trial")} cta="products_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
