import type { Metadata } from "next";

import { webPath, type WebSegment } from "../locale";

/** A page's address in each language it exists in (`/en/pricing`, `/fr/pricing`). */
export type LocalePaths = Partial<Record<WebSegment, string>>;

/** Same path in both languages (every website page but blog articles, whose slugs differ). */
export function samePaths(path: string): LocalePaths {
  return { en: webPath("en", path), fr: webPath("fr", path) };
}

/** Hreflang codes of the website's languages (Q-04-T06). */
export const HREFLANG: Record<WebSegment, string> = { en: "en-CA", fr: "fr-CA" };

/**
 * `<link rel="alternate" hreflang>` targets of a page (Q-04-T06): `en-CA` and `fr-CA` for each
 * language it exists in, and `x-default` → the English page (the language a visitor without a
 * match gets) — the same set on every language version, so the links are reciprocal.
 */
export function hreflangs(paths: LocalePaths): Record<string, string> {
  const out: Record<string, string> = {};
  for (const segment of Object.keys(HREFLANG) as WebSegment[]) {
    const path = paths[segment];
    if (path) out[HREFLANG[segment]] = path;
  }
  const fallback = paths.en ?? paths.fr;
  if (fallback) out["x-default"] = fallback;
  return out;
}

/**
 * The `alternates` metadata of a page: its **canonical** URL (Q-04-T05) — the page in its own
 * language, without query string — and its **hreflang** alternates (Q-04-T06). Paths are
 * relative to `metadataBase` (the canonical origin `NUMO9_SITE_URL`), so they render as
 * `https://www.<domain>/en/pricing` whatever host or parameters the page was reached by.
 */
export function alternatesFor(current: WebSegment, paths: LocalePaths): Metadata["alternates"] {
  const canonical = paths[current];
  return canonical ? { canonical, languages: hreflangs(paths) } : {};
}

/** `alternatesFor` for a page with the same path in both languages. */
export function webAlternates(current: WebSegment, path: string): Metadata["alternates"] {
  return alternatesFor(current, samePaths(path));
}

/**
 * A CMS-driven page (legal) in the languages it is **published** in (X-03-T03): its own address
 * when `page` is published in `current`, plus each language the CMS lists in `page.alternates`.
 * No hreflang ever points at a language whose text isn't on the site.
 */
export function cmsPagePaths(
  current: WebSegment,
  path: string,
  page: { alternates: { locale: string; slug: string }[] } | null,
): LocalePaths {
  if (page === null) return {};
  const paths: LocalePaths = { [current]: webPath(current, path) };
  for (const other of page.alternates) {
    const segment: WebSegment = other.locale.toLowerCase().startsWith("fr") ? "fr" : "en";
    paths[segment] ??= webPath(segment, path);
  }
  return paths;
}

/**
 * Metadata of the French address of a page that exists in English only (X-03 edge case): the
 * canonical is the English page, no hreflang, and the French route is not indexed.
 */
export function englishOnlyAlternates(englishPath: string): Metadata["alternates"] {
  return { canonical: englishPath };
}

/** A blog article's address in its own language and in each translation the CMS knows. */
export function articlePaths(
  segment: WebSegment,
  post: { slug: string; alternates: { locale: string; slug: string }[] },
): LocalePaths {
  const paths: LocalePaths = { [segment]: webPath(segment, `/resources/${post.slug}`) };
  for (const other of post.alternates) {
    const otherSegment: WebSegment = other.locale.toLowerCase().startsWith("fr") ? "fr" : "en";
    if (!(otherSegment in paths)) {
      paths[otherSegment] = webPath(otherSegment, `/resources/${other.slug}`);
    }
  }
  return paths;
}
