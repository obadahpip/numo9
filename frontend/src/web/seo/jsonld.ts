/**
 * JSON-LD structured data of the website (Q-04-T07), typed with schema-dts so every property is a
 * schema.org one:
 *
 * - `organization()` — Numo9 as an Organization (home page): name, URL, logo, contact point;
 * - `softwareApplication()` — Numo9 as a SoftwareApplication with one **Offer per package and
 *   billing interval from the live catalogue** (U-02 prices, CAD, before GST/HST — the same
 *   numbers the pricing page shows; the build-time snapshot when the API is down);
 * - `faqPage()` — the FAQ shown on the page (pricing, for accountants), answers as plain text;
 * - `breadcrumbList()` — the page's trail (absolute URLs);
 * - `article()` — a blog article (BlogPosting): headline, dates, author, image, language.
 *
 * Only facts the page shows: no ratings or reviews are invented (Google shows a software rich
 * result only with genuine ratings — none until real reviews exist), no prices that differ from
 * the catalogue. `<JsonLd>` (`JsonLd.tsx`) renders them as `<script type="application/ld+json">`
 * with `<` escaped, so CMS text can never close the script element.
 */
import type {
  Article,
  BlogPosting,
  BreadcrumbList,
  FAQPage,
  Offer,
  Organization,
  SoftwareApplication,
  WithContext,
} from "schema-dts";

import type { Catalogue, Interval } from "../catalogue/types";
import { absoluteUrl } from "./site";

export type { WithContext };

const CONTEXT = "https://schema.org" as const;

/**
 * The organisation behind the site. `language` (X-03-T05): the page's language — `url` is the
 * home page in that language (`/fr` on French pages); the same `@id` in both languages, and
 * `knowsLanguage` names both.
 */
export function organization({
  origin,
  name = "Numo9",
  email,
  language = "en-CA",
}: {
  origin?: string;
  name?: string;
  email?: string | null;
  language?: string;
}): WithContext<Organization> {
  return {
    "@context": CONTEXT,
    "@type": "Organization",
    "@id": absoluteUrl("/#organization", origin),
    name,
    url: absoluteUrl(isFrench(language) ? "/fr" : "/en", origin),
    logo: absoluteUrl("/icon.svg", origin),
    knowsLanguage: ["en-CA", "fr-CA"],
    areaServed: { "@type": "Country", name: "Canada" },
    ...(email
      ? { contactPoint: { "@type": "ContactPoint", contactType: "customer support", email } }
      : {}),
  };
}

const isFrench = (language: string) => language.toLowerCase().startsWith("fr");

/** Interval in an offer's name, in the page's language (structured data is not catalogue copy). */
const INTERVAL_NAME: Record<"en" | "fr", Record<Interval, string>> = {
  en: { month: "monthly", year: "yearly" },
  fr: { month: "mensuel", year: "annuel" },
};

/** Prices are in Canadian dollars (U-02 catalogue); CAD when a price doesn't say. */
const CURRENCY = "CAD";

const UNIT: Record<Interval, string> = { month: "MON", year: "ANN" };
const DURATION: Record<Interval, string> = { month: "P1M", year: "P1Y" };

/** "1234" cents → "12.34" (schema.org prices are decimal text, no currency symbol). */
export function priceText(cents: number): string {
  return (cents / 100).toFixed(2);
}

export function offers(catalogue: Catalogue, url: string, language = "en-CA"): Offer[] {
  const names = INTERVAL_NAME[isFrench(language) ? "fr" : "en"];
  const out: Offer[] = [];
  for (const pkg of catalogue.packages) {
    for (const interval of ["month", "year"] as const) {
      const price = pkg.prices[interval];
      if (!price) continue;
      out.push({
        "@type": "Offer",
        name: `${pkg.name} (${names[interval]})`,
        sku: `${pkg.code}-${interval}`,
        url,
        price: priceText(price.amount_cents),
        priceCurrency: price.currency || catalogue.currency || CURRENCY,
        availability: "https://schema.org/InStock",
        eligibleRegion: { "@type": "Country", name: "CA" },
        priceSpecification: {
          "@type": "UnitPriceSpecification",
          price: priceText(price.amount_cents),
          priceCurrency: price.currency || catalogue.currency || CURRENCY,
          unitCode: UNIT[interval],
          billingDuration: DURATION[interval],
          valueAddedTaxIncluded: false,
        },
      });
    }
  }
  return out;
}

export function softwareApplication({
  catalogue,
  path,
  description,
  language,
  origin,
}: {
  catalogue: Catalogue;
  path: string;
  description: string;
  language: string;
  origin?: string;
}): WithContext<SoftwareApplication> {
  const url = absoluteUrl(path, origin);
  return {
    "@context": CONTEXT,
    "@type": "SoftwareApplication",
    name: "Numo9",
    description,
    url,
    inLanguage: language,
    applicationCategory: "BusinessApplication",
    applicationSubCategory: "Accounting",
    operatingSystem: "Web",
    publisher: { "@id": absoluteUrl("/#organization", origin) },
    offers: offers(catalogue, url, language),
  };
}

/** Text of an answer: tags dropped, entities of the CMS sanitiser decoded, spaces collapsed. */
export function plainText(html: string): string {
  return html
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/g, " ")
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#39;/g, "'")
    .replace(/\s+/g, " ")
    .trim();
}

export function faqPage(
  items: { question: string; answer: string }[],
  language?: string,
): WithContext<FAQPage> {
  return {
    "@context": CONTEXT,
    "@type": "FAQPage",
    ...(language ? { inLanguage: language } : {}),
    mainEntity: items.map((item) => ({
      "@type": "Question",
      name: plainText(item.question),
      acceptedAnswer: { "@type": "Answer", text: plainText(item.answer) },
    })),
  };
}

export function breadcrumbList(
  trail: { name: string; path: string }[],
  origin?: string,
): WithContext<BreadcrumbList> {
  return {
    "@context": CONTEXT,
    "@type": "BreadcrumbList",
    itemListElement: trail.map((crumb, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name: crumb.name,
      item: absoluteUrl(crumb.path, origin),
    })),
  };
}

export function article({
  title,
  description,
  path,
  language,
  publishedAt,
  author,
  image,
  origin,
}: {
  title: string;
  description?: string;
  path: string;
  language: string;
  publishedAt: string | null;
  author: string;
  image?: string | null;
  origin?: string;
}): WithContext<BlogPosting> {
  const url = absoluteUrl(path, origin);
  const posting: BlogPosting & Article = {
    "@type": "BlogPosting",
    headline: title.length > 110 ? `${title.slice(0, 109)}…` : title,
    url,
    mainEntityOfPage: url,
    inLanguage: language,
    author: author
      ? { "@type": "Person", name: author }
      : { "@type": "Organization", name: "Numo9" },
    publisher: { "@id": absoluteUrl("/#organization", origin) },
    ...(description ? { description } : {}),
    ...(publishedAt ? { datePublished: publishedAt, dateModified: publishedAt } : {}),
    ...(image ? { image: absoluteUrl(image, origin) } : {}),
  };
  return { "@context": CONTEXT, ...posting } as WithContext<BlogPosting>;
}

/** JSON for a `<script type="application/ld+json">`: `<` escaped so text can't end the script. */
export function serializeJsonLd(data: object | object[]): string {
  return JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026");
}
