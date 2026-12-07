import type { MetadataRoute } from "next";

import { fetchBlogList, fetchBlogPost } from "@/website/cms/api";

import { LEGAL_DOCS, PRODUCT_CODES } from "../content/pages";
import { WEB_SEGMENTS, type WebSegment } from "../locale";
import { articlePaths, samePaths, type LocalePaths } from "./alternates";
import { absoluteUrl } from "./site";

/**
 * The website's sitemap (Q-04-T05): every indexable page in both languages, each entry with its
 * language alternates (`<xhtml:link rel="alternate" hreflang>` for en-CA, fr-CA and x-default →
 * English), absolute URLs on the canonical origin. Sign-up funnels (`/start/*`, noindex) and app
 * pages are not listed. Built with Next's metadata route (`app/sitemap.ts`) rather than the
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
  ...LEGAL_DOCS.map((doc) => `/legal/${doc}`),
];

export interface Article {
  segment: WebSegment;
  paths: LocalePaths;
  publishedAt: string | null;
}

/** Hreflang codes of the website (Q-04-T06). */
export const HREFLANG: Record<WebSegment, string> = { en: "en-CA", fr: "fr-CA" };

function languages(paths: LocalePaths, origin?: string): Record<string, string> {
  const out: Record<string, string> = {};
  for (const segment of WEB_SEGMENTS) {
    const path = paths[segment];
    if (path) out[HREFLANG[segment]] = absoluteUrl(path, origin);
  }
  const fallback = paths.en ?? paths.fr;
  if (fallback) out["x-default"] = absoluteUrl(fallback, origin);
  return out;
}

export function buildSitemap(
  articles: Article[],
  { origin, now = new Date() }: { origin?: string; now?: Date } = {},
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
