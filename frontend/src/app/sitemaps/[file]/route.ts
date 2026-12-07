import { resolveSitemap } from "next/dist/build/webpack/loaders/metadata/resolve-route-data";

import {
  buildSitemap,
  collectArticles,
  collectLegal,
  localeSitemap,
  SITEMAP_FILES,
} from "@/web/seo/sitemap";

/**
 * `/sitemaps/en-ca.xml` and `/sitemaps/fr-ca.xml` (X-03-T04): the sitemap of one language —
 * pages, published legal pages and articles of that language only, each with its hreflang
 * alternates. Regenerated at most hourly, like `/sitemap.xml`; any other file name is a 404.
 */
export const revalidate = 3600;

export function generateStaticParams() {
  return Object.keys(SITEMAP_FILES).map((file) => ({ file }));
}

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ file: string }> },
): Promise<Response> {
  const { file } = await params;
  const segment = SITEMAP_FILES[file];
  if (segment === undefined) return new Response("Not Found", { status: 404 });
  const [articles, legal] = await Promise.all([collectArticles(), collectLegal()]);
  const xml = resolveSitemap(localeSitemap(segment, buildSitemap(articles, { legal })));
  return new Response(xml, {
    headers: {
      "Content-Type": "application/xml",
      "Cache-Control": "public, max-age=0, must-revalidate",
    },
  });
}
