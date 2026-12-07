import type { MetadataRoute } from "next";

import { absoluteUrl, indexable, PRIVATE_PATHS, siteEnv } from "@/web/seo/site";

/**
 * robots.txt per environment (Q-04-T04): production lets crawlers read the website (`/en`, `/fr`,
 * the developer portal) and keeps them out of the app, pay pages and APIs, and names the sitemap;
 * every other environment (staging, development) disallows everything.
 */
export default function robots(): MetadataRoute.Robots {
  if (!indexable(siteEnv())) {
    return { rules: [{ userAgent: "*", disallow: "/" }] };
  }
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: [...PRIVATE_PATHS] }],
    sitemap: absoluteUrl("/sitemap.xml"),
  };
}
