import type { MetadataRoute } from "next";

import { buildSitemap, collectArticles, collectLegal } from "@/web/seo/sitemap";

/** `/sitemap.xml` (Q-04-T05): website pages, published legal pages and blog articles. */
export const revalidate = 3600;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const [articles, legal] = await Promise.all([collectArticles(), collectLegal()]);
  return buildSitemap(articles, { legal });
}
