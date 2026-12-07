import "@/web/content/register";

import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { getFormatMessage } from "@/i18n/server";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { isProductCode, PRODUCT_CODES, productSlug, type ProductCode } from "@/web/content/pages";
import { isWebSegment, webPath, type WebSegment } from "@/web/locale";
import { navMessages, WEB_PRODUCTS } from "@/web/nav";
import { productMessages as m } from "@/web/products/messages";
import { ProductTiles } from "@/web/products/ProductTiles";
import { ButtonLink, CtaBand, Eyebrow, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { breadcrumbList } from "@/web/seo/jsonld";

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
 * summary, trial and pricing actions) — never a dead end. The other four products close the page.
 */
export default async function ProductPage({ params }: Params) {
  const [{ segment, code, info, page }, fm] = await Promise.all([
    resolve(params),
    getFormatMessage(),
  ]);
  const path = webPath(segment, info.path);
  const crumbs = breadcrumbList([
    { name: "Numo9", path: webPath(segment, "/") },
    { name: fm(navMessages.products), path: webPath(segment, "/products") },
    { name: fm(info.name), path },
  ]);
  return (
    <main
      id="main"
      tabIndex={-1}
      className="outline-none"
      data-product={code}
      data-source={page ? "cms" : "fallback"}
    >
      <JsonLd data={crumbs} />
      {page ? (
        <>
          {page.blocks[0]?.type === "hero" ? null : <h1 className="sr-only">{page.title}</h1>}
          <CmsSections page={page} fm={fm} path={path} />
        </>
      ) : (
        <>
          <Section surface="ink" labelledBy="product-hero" testId="product-hero">
            <Eyebrow onInk>{fm(info.name)}</Eyebrow>
            <h1
              id="product-hero"
              className="mt-4 max-w-4xl text-web-display-sm font-extrabold md:text-web-display-lg"
            >
              {fm(info.name)}
            </h1>
            <p className="mt-6 max-w-2xl text-web-lead text-web-text-on-ink-muted">
              {fm(m.fallbackLead, { line: fm(info.line) })}
            </p>
            <div className="mt-8 flex flex-col gap-3 md:flex-row">
              <ButtonLink href={webPath(segment, "/start/trial")} cta={`product_${code}_trial`}>
                {fm(m.startTrial)}
              </ButtonLink>
              <ButtonLink
                href={webPath(segment, "/pricing")}
                kind="secondaryOnInk"
                cta={`product_${code}_pricing`}
              >
                {fm(m.seePackages)}
              </ButtonLink>
            </div>
          </Section>
          <CtaBand
            id="product-cta"
            title={fm(m.ctaTitle)}
            body={fm(m.ctaBody)}
            action={
              <ButtonLink
                href={webPath(segment, "/start/trial")}
                kind="inkOnSun"
                cta={`product_${code}_band_trial`}
              >
                {fm(m.startTrial)}
              </ButtonLink>
            }
          />
        </>
      )}
      <Section surface="mist" labelledBy="product-others" testId="product-others">
        <h2
          id="product-others"
          className="text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {fm(m.otherProducts)}
        </h2>
        <ProductTiles
          segment={segment}
          fm={fm}
          except={code}
          className="md:grid-cols-2 lg:grid-cols-4"
        />
      </Section>
    </main>
  );
}
