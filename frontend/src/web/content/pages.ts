/**
 * Which CMS page (Q-03, `website_cms`) feeds which website address (Q-01). The CMS keeps its own
 * slugs (`products-payroll`, `legal-privacy`, `about` …, see
 * `backend/numo9/website_cms/seed/initial_pages.json`); the website shows them under the sitemap's
 * paths (`/products/payroll`, `/legal/privacy`, `/about`) in both languages.
 */
import type { CmsLocale } from "@/website/cms/types";

import { webPath, type WebSegment } from "../locale";
import type { WebProduct } from "../nav";

export type ProductCode = WebProduct["code"];
export const PRODUCT_CODES: readonly ProductCode[] = [
  "accounting",
  "tax",
  "payroll",
  "inventory",
  "finance",
];

export const LEGAL_DOCS = ["terms", "privacy", "acceptable-use", "cookies", "security"] as const;
export type LegalDoc = (typeof LEGAL_DOCS)[number];

export function isProductCode(value: string): value is ProductCode {
  return (PRODUCT_CODES as readonly string[]).includes(value);
}

export function isLegalDoc(value: string): value is LegalDoc {
  return (LEGAL_DOCS as readonly string[]).includes(value);
}

/** "en" → "en-ca", "fr" → "fr-ca" (the CMS's language codes). */
export function cmsLocaleOf(segment: WebSegment): CmsLocale {
  return segment === "fr" ? "fr-ca" : "en-ca";
}

export function segmentOfCmsLocale(locale: string): WebSegment {
  return locale.toLowerCase().startsWith("fr") ? "fr" : "en";
}

export const productSlug = (code: ProductCode) => `products-${code}`;
export const legalSlug = (doc: LegalDoc) => `legal-${doc}`;

/** CMS slug → path inside the locale tree, for every CMS page the website shows. */
const WEB_PATHS: ReadonlyMap<string, string> = new Map<string, string>([
  ["about", "/about"],
  ["contact", "/contact"],
  ...PRODUCT_CODES.map((code): [string, string] => [productSlug(code), `/products/${code}`]),
  ...LEGAL_DOCS.map((doc): [string, string] => [legalSlug(doc), `/legal/${doc}`]),
]);

/** The website path of a CMS page (`products-tax` in fr-ca → `/fr/produits/taxes`), or null. */
export function webPathOfCmsPage(locale: string, slug: string): string | null {
  const path = WEB_PATHS.get(slug);
  if (path === undefined) return null;
  return webPath(segmentOfCmsLocale(locale), path);
}
