import "@/web/content/register";

import { PRODUCT_TONES } from "@numo9/ui/server-safe";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { getFormatMessage } from "@/i18n/server";
import { loadCatalogue } from "@/web/catalogue/load";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { isProductCode, PRODUCT_CODES, productSlug, type ProductCode } from "@/web/content/pages";
import { WebIcon } from "@/web/icons";
import { isWebSegment, webPath, WEB_LOCALES, type WebSegment } from "@/web/locale";
import { navMessages, WEB_PRODUCTS } from "@/web/nav";
import { productMessages as m } from "@/web/products/messages";
import { ProductTiles } from "@/web/products/ProductTiles";
import { ProductPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { breadcrumbList } from "@/web/seo/jsonld";
import { ButtonLink, CtaBand, PageHero, Section, SectionTitle, Specimen } from "@/web/ui";

/** How many of the product's features the page lists; the pricing page has them all. */
const SHOWN_FEATURES = 12;

interface Params {
  params: Promise<{ locale: string; product: string }>;
}

/** Only the five products exist; `/en/products/other` is the website 404. */
export const dynamicParams = false;

export function generateStaticParams() {
  return PRODUCT_CODES.map((product) => ({ product }));
}

async function resolve(params: Params["params"]) {
  const { locale, product } = await params;
  if (!isProductCode(product)) notFound();
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  const info = WEB_PRODUCTS.find((p) => p.code === product)!;
  const page = await contentSource().page(segment, productSlug(product));
  return { segment, code: product as ProductCode, info, page };
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const [{ segment, code, page, info }, fm] = await Promise.all([
    resolve(params),
    getFormatMessage(),
  ]);
  return {
    title: page?.meta_title || fm(info.name),
    description: page?.meta_description || fm(info.line),
    alternates: webAlternates(segment, `/products/${code}`),
    robots: page?.preview ? { index: false, follow: false } : undefined,
  };
}

/**
 * Product page template (Q-01-T10) ×5 — Accounting, Tax, Payroll, Inventory, Finance — driven by
 * the CMS page `products-<code>` (Q-03 blocks: hero, product highlight, feature grid, FAQ, CTA …
 * in the order the editor set) in the page's language. When the CMS has no published page in that
 * language or can't be reached, the page still answers with the catalogue copy (name, one-line
 * summary, what you can do in it, trial and pricing actions) — never a dead end. The page wears
 * the product's tone (Z-03); the other four products close it.
 */
export default async function ProductPage({ params }: Params) {
  const [{ segment, code, info, page }, fm] = await Promise.all([
    resolve(params),
    getFormatMessage(),
  ]);
  const path = webPath(segment, info.path);
  const tone = PRODUCT_TONES[code] ?? "sun";
  const trial = webPath(segment, "/start/trial");
  const crumbs = breadcrumbList([
    { name: "Numo9", path: webPath(segment, "/") },
    { name: fm(navMessages.products), path: webPath(segment, "/products") },
    { name: fm(info.name), path },
  ]);
  const specimen = (
    <Specimen tone={tone}>
      <ProductPaper code={code} fm={fm} locale={WEB_LOCALES[segment]} />
    </Specimen>
  );
  // What a person does in the product, in the catalogue's own words (the rest only reads).
  const features = page
    ? []
    : (await loadCatalogue(segment)).catalogue.feature_matrix.features.filter(
        (feature) => feature.product === code && !feature.is_read_only,
      );
  return (
    <main
      id="main"
      tabIndex={-1}
      className="outline-none"
      data-product={code}
      data-tone={tone}
      data-source={page ? "cms" : "fallback"}
    >
      <JsonLd data={crumbs} />
      {page ? (
        <>
          {page.blocks[0]?.type === "hero" ? null : <h1 className="sr-only">{page.title}</h1>}
          <CmsSections page={page} fm={fm} path={path} heroAside={specimen} />
        </>
      ) : (
        <>
          <PageHero
            id="product-hero"
            testId="product-hero"
            title={fm(info.name)}
            lead={fm(m.fallbackLead, { line: fm(info.line) })}
            aside={specimen}
          >
            <div className="flex flex-col gap-3 md:flex-row">
              <ButtonLink href={trial} cta={`product_${code}_trial`}>
                {fm(m.startTrial)}
              </ButtonLink>
              <ButtonLink
                href={webPath(segment, "/pricing")}
                kind="secondary"
                cta={`product_${code}_pricing`}
              >
                {fm(m.seePackages)}
              </ButtonLink>
            </div>
          </PageHero>
          {features.length ? (
            <Section labelledBy="product-features" testId="product-features">
              <div className="grid gap-x-16 gap-y-8 lg:grid-cols-[1fr_2fr]">
                <div>
                  <SectionTitle id="product-features">{fm(m.canDo)}</SectionTitle>
                  {features.length > SHOWN_FEATURES ? (
                    <Link
                      href={webPath(segment, "/pricing")}
                      className="mt-5 inline-flex min-h-11 items-center font-semibold underline"
                    >
                      {fm(m.allFeatures, { count: features.length })}
                    </Link>
                  ) : null}
                </div>
                <ul className="grid content-start gap-x-10 md:grid-cols-2">
                  {features.slice(0, SHOWN_FEATURES).map((feature) => (
                    <li key={feature.key} className="flex gap-3.5 border-t border-web-rule py-4">
                      <span className="grid size-7 shrink-0 place-items-center rounded-[9px] bg-tone-note text-tone-ink">
                        <WebIcon name="check" size={18} />
                      </span>
                      {feature.description}
                    </li>
                  ))}
                </ul>
              </div>
            </Section>
          ) : null}
        </>
      )}
      <Section surface="wash" labelledBy="product-others" testId="product-others">
        <SectionTitle id="product-others">{fm(m.otherProducts)}</SectionTitle>
        <ProductTiles
          segment={segment}
          fm={fm}
          except={code}
          className="md:grid-cols-2 lg:grid-cols-4"
        />
      </Section>
      {page ? null : (
        <CtaBand
          id="product-cta"
          title={fm(m.ctaTitle)}
          body={fm(m.ctaBody)}
          action={
            <ButtonLink href={trial} cta={`product_${code}_band_trial`}>
              {fm(m.startTrial)}
            </ButtonLink>
          }
        />
      )}
    </main>
  );
}
