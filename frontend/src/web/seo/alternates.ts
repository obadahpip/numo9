import type { Metadata } from "next";

import { webPath, type WebSegment } from "../locale";

/** A page's address in each language it exists in (`/en/pricing`, `/fr/pricing`). */
export type LocalePaths = Partial<Record<WebSegment, string>>;

/** Same path in both languages (every website page but blog articles, whose slugs differ). */
export function samePaths(path: string): LocalePaths {
  return { en: webPath("en", path), fr: webPath("fr", path) };
}

/**
 * The `alternates` metadata of a page (Q-04-T05): its **canonical** URL — the page in its own
 * language, without query string (relative to `metadataBase`, the canonical origin
 * `NUMO9_SITE_URL`, so `https://www.<domain>/en/pricing` whatever host or parameters it was
 * reached by).
 */
export function alternatesFor(current: WebSegment, paths: LocalePaths): Metadata["alternates"] {
  const canonical = paths[current];
  return canonical ? { canonical } : {};
}

/** `alternatesFor` for a page with the same path in both languages. */
export function webAlternates(current: WebSegment, path: string): Metadata["alternates"] {
  return alternatesFor(current, samePaths(path));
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
