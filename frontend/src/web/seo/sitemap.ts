import type { MetadataRoute } from "next";

import { fetchBlogList, fetchBlogPost, fetchPublishedPage } from "@/website/cms/api";

import { LEGAL_DOCS, legalSlug, PRODUCT_CODES } from "../content/pages";
import { WEB_SEGMENTS, webPath, type WebSegment } from "../locale";
import { articlePaths, hreflangs, samePaths, type LocalePaths } from "./alternates";
import { absoluteUrl } from "./site";

/**
 * The website's sitemap (Q-04-T05): every indexable page in both languages, each entry with its
 * language alternates (`<xhtml:link rel="alternate" hreflang>` for en-CA, fr-CA and x-default →
 * English), absolute URLs on the canonical origin. Sign-up funnels (`/start/*`, noindex), app
 * pages and legal pages whose text is not published yet (they say "being finalised", noindex)
 * are not listed. Built with Next's metadata route (`app/sitemap.ts`) rather than the
 * next-sitemap post-build step: the blog lives in the CMS and changes without a build, so the
 * sitemap is generated on request (cached) from the same public content API the pages read.
 */
export const SITEMAP_PATHS: readonly string[] = [
  "/",
  "/products",
  ...PRODUCT_CODES.map((code) => `/products/${code}`),
  "/pricing",
  "/accountants",
  "/demo",
  "/resources",
  "/about",
  "/contact",
];

export interface Article {
  segment: WebSegment;
  paths: LocalePaths;
  publishedAt: string | null;
}

/** The page's hreflang alternates (the same set as its `<link>` tags) as absolute URLs. */
function languages(paths: LocalePaths, origin?: string): Record<string, string> {
  return Object.fromEntries(
    Object.entries(hreflangs(paths)).map(([code, path]) => [code, absoluteUrl(path, origin)]),
  );
}

export function buildSitemap(
  articles: Article[],
  {
    origin,
    now = new Date(),
    legal = [],
  }: { origin?: string; now?: Date; legal?: LocalePaths[] } = {},
): MetadataRoute.Sitemap {
  const entries: MetadataRoute.Sitemap = [];
  for (const path of SITEMAP_PATHS) {
    const paths = samePaths(path);
    for (const segment of WEB_SEGMENTS) {
      entries.push({
        url: absoluteUrl(paths[segment]!, origin),
        lastModified: now,
        changeFrequency: path === "/pricing" ? "daily" : "weekly",
        priority: path === "/" ? 1 : path.split("/").length > 2 ? 0.6 : 0.8,
        alternates: { languages: languages(paths, origin) },
      });
    }
  }
  for (const paths of legal) {
    for (const segment of WEB_SEGMENTS) {
      const path = paths[segment];
      if (!path) continue;
      entries.push({
        url: absoluteUrl(path, origin),
        lastModified: now,
        changeFrequency: "monthly",
        priority: 0.3,
        alternates: { languages: languages(paths, origin) },
      });
    }
  }
  const seen = new Set(entries.map((e) => e.url));
  for (const article of articles) {
    const url = absoluteUrl(article.paths[article.segment]!, origin);
    if (seen.has(url)) continue;
    seen.add(url);
    entries.push({
      url,
      lastModified: article.publishedAt ? new Date(article.publishedAt) : now,
      changeFrequency: "monthly",
      priority: 0.5,
      alternates: { languages: languages(article.paths, origin) },
    });
  }
  return entries;
}

/**
 * Locale-aware sitemaps (X-03-T04): one file per language — `/sitemaps/en-ca.xml` and
 * `/sitemaps/fr-ca.xml` (`app/sitemaps/[file]/route.ts`), named in robots.txt and submitted to
 * Search Console. Each lists only the pages **published in its language** — a legal page or
 * article that exists in English only is not in the French file (its French address is a
 * noindex notice, T03) — with the same hreflang alternates as the combined `/sitemap.xml`.
 */
export const SITEMAP_FILES: Readonly<Record<string, WebSegment>> = {
  "en-ca.xml": "en",
  "fr-ca.xml": "fr",
};

export function sitemapFile(segment: WebSegment): string {
  return `/sitemaps/${segment === "fr" ? "fr-ca" : "en-ca"}.xml`;
}

/** The entries of `segment`'s sitemap: the combined sitemap's URLs in that language tree. */
export function localeSitemap(
  segment: WebSegment,
  entries: MetadataRoute.Sitemap,
  origin?: string,
): MetadataRoute.Sitemap {
  const root = absoluteUrl(`/${segment}`, origin);
  return entries.filter((entry) => entry.url === root || entry.url.startsWith(`${root}/`));
}

/** Every published article in both languages, with its translations (CMS public API). */
export async function collectArticles(
  read = { list: fetchBlogList, post: fetchBlogPost },
  maxPages = 20,
): Promise<Article[]> {
  const articles: Article[] = [];
  for (const segment of WEB_SEGMENTS) {
    const locale = segment === "fr" ? "fr-ca" : "en-ca";
    for (let page = 1; page <= maxPages; page += 1) {
      const list = await read.list(locale, page).catch(() => null);
      if (!list) break;
      for (const summary of list.results) {
        const post = await read.post(locale, summary.slug).catch(() => null);
        articles.push({
          segment,
          paths: articlePaths(segment, post ?? { slug: summary.slug, alternates: [] }),
          publishedAt: summary.published_at,
        });
      }
      if (page >= list.pages) break;
    }
  }
  return articles;
}

/** The legal pages whose text is published, in the languages it is published in. */
export async function collectLegal(read = fetchPublishedPage): Promise<LocalePaths[]> {
  const out: LocalePaths[] = [];
  for (const doc of LEGAL_DOCS) {
    const paths: LocalePaths = {};
    for (const segment of WEB_SEGMENTS) {
      const locale = segment === "fr" ? "fr-ca" : "en-ca";
      const page = await read(locale, legalSlug(doc)).catch(() => null);
      if (page) paths[segment] = webPath(segment, `/legal/${doc}`);
    }
    if (paths.en || paths.fr) out.push(paths);
  }
  return out;
}
