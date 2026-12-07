/**
 * Locale routing of the public website (Q-01-T05, X-03-T02). The site lives under a short language
 * prefix — `/en/…` (English, Canada — the default) and `/fr/…` (French, Canada) — with
 * **localised slugs** in French (ADR-0021 URL strategy): `/en/pricing` ↔ `/fr/tarifs`,
 * `/en/products/payroll` ↔ `/fr/produits/paie`. The Next.js route tree keeps one set of
 * (English) folder names — the *internal* path; `webPath` writes the public address of a page in
 * each language and the middleware rewrites a French address to its internal route (and sends
 * the English spelling of a French page, `/fr/pricing`, to `/fr/tarifs` with a 301). Blog
 * articles keep their own CMS slug in each language. The app itself keeps locale-free URLs
 * (A-10-T13): only website paths carry a prefix.
 *
 * The middleware turns the prefix into the request header `x-numo9-locale`, which the next-intl
 * request config (`src/i18n/request.ts`) prefers over the locale cookie, so `<html lang>`, the
 * message catalogue and formatting follow the URL. The pseudo-locale en-XA (+30 % text, Q-01-T24)
 * replaces English on website pages when it is enabled and chosen in the locale cookie.
 */
import { PSEUDO_LOCALE, type AppLocale, type Locale } from "@/i18n/locales";

export const WEB_LOCALES = { en: "en-CA", fr: "fr-CA" } as const satisfies Record<string, Locale>;
export type WebSegment = keyof typeof WEB_LOCALES;
export const WEB_SEGMENTS = Object.keys(WEB_LOCALES) as WebSegment[];
export const DEFAULT_SEGMENT: WebSegment = "en";

/** Request header carrying the website locale from the middleware to the i18n request config. */
export const WEB_LOCALE_HEADER = "x-numo9-locale";

const PREFIX = /^\/(en|fr)(?=\/|$)/;

export function isWebSegment(value: string | undefined | null): value is WebSegment {
  return value === "en" || value === "fr";
}

/** `/fr/pricing` → "fr"; app paths (`/o/acme/home`, `/login`) → null. */
export function segmentOfPath(pathname: string): WebSegment | null {
  const match = PREFIX.exec(pathname);
  return match ? (match[1] as WebSegment) : null;
}

/** The locale a website path renders in, or null for app paths. */
export function webLocaleForPath(
  pathname: string,
  { cookie, pseudo = false }: { cookie?: string | null; pseudo?: boolean } = {},
): AppLocale | null {
  const segment = segmentOfPath(pathname);
  if (segment === null) return null;
  if (segment === "en" && pseudo && cookie === PSEUDO_LOCALE) return PSEUDO_LOCALE;
  return WEB_LOCALES[segment];
}

/** "en-CA" | "fr-CA" | "en-XA" → the URL prefix ("en" | "fr"). */
export function segmentForLocale(locale: string): WebSegment {
  return locale.toLowerCase().startsWith("fr") ? "fr" : "en";
}

/**
 * French slugs of the website's sections (first path segment) and of the pages under them
 * (second segment). Anything not listed keeps its name in both languages (`/demo`, `/contact`,
 * blog article slugs, which the CMS localises itself).
 */
export const FR_SECTION_SLUGS: Readonly<Record<string, string>> = {
  products: "produits",
  pricing: "tarifs",
  accountants: "comptables",
  resources: "ressources",
  about: "a-propos",
  legal: "juridique",
  start: "commencer",
};

export const FR_PAGE_SLUGS: Readonly<Record<string, Readonly<Record<string, string>>>> = {
  products: {
    accounting: "comptabilite",
    tax: "taxes",
    payroll: "paie",
    inventory: "inventaire",
  },
  legal: {
    terms: "conditions-utilisation",
    privacy: "confidentialite",
    "acceptable-use": "utilisation-acceptable",
    cookies: "temoins",
    security: "securite",
  },
  start: { trial: "essai", accountant: "comptable" },
};

const invert = (map: Readonly<Record<string, string>>): Record<string, string> =>
  Object.fromEntries(Object.entries(map).map(([en, fr]) => [fr, en]));
const EN_SECTION_OF = invert(FR_SECTION_SLUGS);
const EN_PAGE_OF: Record<string, Record<string, string>> = Object.fromEntries(
  Object.entries(FR_PAGE_SLUGS).map(([section, pages]) => [section, invert(pages)]),
);

function split(path: string): string[] {
  return path.split("/").filter(Boolean);
}

/**
 * Internal (English) path → its public address in `segment`, without the prefix:
 * `localisePath("fr", "/products/payroll")` → `/produits/paie`. Idempotent: a path already in
 * French comes back unchanged. English is the internal spelling.
 */
export function localisePath(segment: WebSegment, path: string): string {
  const internal = internalPath(path);
  if (segment === "en") return internal;
  const [section, page, ...rest] = split(internal);
  if (section === undefined) return "/";
  const parts = [FR_SECTION_SLUGS[section] ?? section];
  if (page !== undefined) parts.push(FR_PAGE_SLUGS[section]?.[page] ?? page);
  return `/${[...parts, ...rest].join("/")}`;
}

/**
 * Public path inside the locale tree (either spelling) → the internal route path:
 * `/tarifs` → `/pricing`, `/produits/paie` → `/products/payroll`, `/pricing` → `/pricing`.
 */
export function internalPath(path: string): string {
  const [section, page, ...rest] = split(path);
  if (section === undefined) return "/";
  const en = EN_SECTION_OF[section] ?? section;
  const parts = [en];
  if (page !== undefined) parts.push(EN_PAGE_OF[en]?.[page] ?? page);
  return `/${[...parts, ...rest].join("/")}`;
}

/**
 * The public address of a website page: `webPath("fr", "/pricing")` → `/fr/tarifs`,
 * `webPath("en", "/pricing")` → `/en/pricing`, `webPath("en")` → `/en`. `path` is the internal
 * (English) path; a query string or fragment is kept.
 */
export function webPath(segment: WebSegment, path = "/"): string {
  const clean = path.startsWith("/") ? path : `/${path}`;
  const cut = clean.search(/[?#]/);
  const base = cut === -1 ? clean : clean.slice(0, cut);
  const tail = cut === -1 ? "" : clean.slice(cut);
  const local = localisePath(segment, base);
  return (local === "/" ? `/${segment}` : `/${segment}${local}`) + tail;
}

/** The internal path of a website address (either language): `/fr/produits/paie` → `/products/payroll`. */
export function pathWithoutLocale(pathname: string): string {
  const segment = segmentOfPath(pathname);
  if (segment === null) return pathname;
  return internalPath(pathname.slice(segment.length + 1) || "/");
}

/**
 * The same page in the other language: `/en/pricing` → `/fr/tarifs`, `/fr/tarifs` →
 * `/en/pricing` (query string kept). App paths go to the other language's home page. Pages whose
 * slug differs per language in the CMS (blog articles) are switched with their alternates
 * (`LanguageSwitch`, X-03-T09).
 */
export function switchLocalePath(pathname: string, to: WebSegment): string {
  const cut = pathname.search(/[?#]/);
  const path = cut === -1 ? pathname : pathname.slice(0, cut);
  const tail = cut === -1 ? "" : pathname.slice(cut);
  if (segmentOfPath(path) === null) return webPath(to);
  return webPath(to, pathWithoutLocale(path)) + tail;
}

/**
 * The canonical public spelling of a website address: `/fr/pricing` → `/fr/tarifs`,
 * `/en/tarifs` → `/en/pricing`; null when it is already canonical or not a website path.
 */
export function canonicalWebPath(pathname: string): string | null {
  const segment = segmentOfPath(pathname);
  if (segment === null) return null;
  const canonical = webPath(segment, pathWithoutLocale(pathname));
  const current = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return canonical === current ? null : canonical;
}
