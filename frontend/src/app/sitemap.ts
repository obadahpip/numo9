import type { MetadataRoute } from "next";

import { buildSitemap, collectArticles } from "@/web/seo/sitemap";

/** `/sitemap.xml` (Q-04-T05): website pages and blog articles with language alternates. */
export const revalidate = 3600;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  return buildSitemap(await collectArticles());
}
