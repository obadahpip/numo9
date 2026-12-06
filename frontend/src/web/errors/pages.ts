import type { MessageDescriptor } from "@/i18n";

import { navMessages, WEB_PRODUCTS } from "../nav";
import { errorMessages } from "./messages";

/** Pages offered by the 404 search and key links (path inside the locale tree + its label). */
export interface SitePage {
  path: string;
  label: MessageDescriptor;
  /** Extra words that find the page (English and French). */
  keywords: string;
}

export const SITE_PAGES: readonly SitePage[] = [
  { path: "/", label: errorMessages.home, keywords: "home accueil numo9" },
  {
    path: "/pricing",
    label: navMessages.pricing,
    keywords: "pricing prices packages plans prix forfaits tarifs founding fondatrice",
  },
  {
    path: "/accountants",
    label: navMessages.accountants,
    keywords: "accountants bookkeepers practice comptables cabinet free gratuit",
  },
  { path: "/demo", label: navMessages.demo, keywords: "demo démo try essayer sample exemple" },
  {
    path: "/start/trial",
    label: navMessages.startTrial,
    keywords: "trial essai sign up signup inscription start commencer",
  },
  ...WEB_PRODUCTS.map((p) => ({
    path: p.path,
    label: p.name,
    keywords: `${p.code} product produit`,
  })),
];

/** The six key links of the 404 page. */
export const KEY_PAGES = [
  "/",
  "/pricing",
  "/accountants",
  "/demo",
  "/start/trial",
  "/products/payroll",
];

const fold = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** Pages whose label or keywords contain every word of the query (accents and case ignored). */
export function searchPages(query: string, label: (page: SitePage) => string): SitePage[] {
  const words = fold(query).split(/\s+/).filter(Boolean);
  if (words.length === 0) return [];
  return SITE_PAGES.filter((page) => {
    const haystack = fold(`${label(page)} ${page.keywords} ${page.path}`);
    return words.every((word) => haystack.includes(word));
  });
}
