/**
 * Locale routing of the public website (Q-01-T05). The site lives under a short language prefix —
 * `/en/…` (English, Canada — the default) and `/fr/…` (French, Canada) — with the same slugs in
 * both languages (one-to-one hreflang pairs, Q-04-T06). The app itself keeps locale-free URLs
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

/** `webPath("fr", "/pricing")` → `/fr/pricing`; `webPath("en", "/")` → `/en`. */
export function webPath(segment: WebSegment, path = "/"): string {
  const clean = path.startsWith("/") ? path : `/${path}`;
  return clean === "/" ? `/${segment}` : `/${segment}${clean}`;
}

/** The same page in the other language: `/en/pricing?x=1` → `/fr/pricing?x=1`. */
export function switchLocalePath(pathname: string, to: WebSegment): string {
  const segment = segmentOfPath(pathname);
  if (segment === null) return webPath(to);
  return `/${to}${pathname.slice(segment.length + 1)}`;
}

/** The path inside the locale tree: `/fr/products/tax` → `/products/tax`, `/en` → `/`. */
export function pathWithoutLocale(pathname: string): string {
  const segment = segmentOfPath(pathname);
  if (segment === null) return pathname;
  return pathname.slice(segment.length + 1) || "/";
}
