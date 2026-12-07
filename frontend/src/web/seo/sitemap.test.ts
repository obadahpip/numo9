import { resolveSitemap } from "next/dist/build/webpack/loaders/metadata/resolve-route-data";

import { webAlternates, articlePaths, alternatesFor } from "./alternates";
import { buildSitemap, collectArticles, collectLegal, SITEMAP_PATHS } from "./sitemap";

/** Q-04-T05 — sitemap with locale alternates validates; canonical tags. */
const ORIGIN = "https://www.numo9.ca";
const article = {
  segment: "en" as const,
  paths: { en: "/en/resources/gst-basics", fr: "/fr/ressources/tps-notions" },
  publishedAt: "2026-11-30T15:00:00Z",
};

describe("sitemap (Q-04-T05)", () => {
  it("lists every indexable page in both languages, no funnel or app page", () => {
    const entries = buildSitemap([], { origin: ORIGIN });
    const urls = entries.map((e) => e.url);
    expect(urls).toHaveLength(SITEMAP_PATHS.length * 2);
    expect(new Set(urls).size).toBe(urls.length);
    expect(urls).toContain("https://www.numo9.ca/en");
    expect(urls).toContain("https://www.numo9.ca/fr/produits/paie");
    expect(urls.some((u) => u.includes("/legal/"))).toBe(false); // none published here
    expect(urls.some((u) => u.includes("/start/") || u.includes("/o/"))).toBe(false);
    for (const url of urls) expect(url.startsWith(`${ORIGIN}/`)).toBe(true);
  });

  it("every entry names its language alternates, reciprocally, with x-default", () => {
    const entries = buildSitemap([article, { ...article, segment: "fr" }], { origin: ORIGIN });
    const byUrl = new Map(entries.map((e) => [e.url, e]));
    for (const entry of entries) {
      const languages = entry.alternates!.languages as Record<string, string>;
      expect(Object.keys(languages).sort()).toEqual(["en-CA", "fr-CA", "x-default"]);
      expect(Object.values(languages)).toContain(entry.url);
      expect(languages["x-default"]).toBe(languages["en-CA"]);
      for (const other of Object.values(languages)) {
        // the alternate lists the same set back (hreflang return links)
        expect(byUrl.get(other)?.alternates?.languages).toEqual(languages);
      }
    }
  });

  it("renders valid sitemap XML (urlset, loc, lastmod, xhtml:link alternates)", () => {
    const xml = resolveSitemap(buildSitemap([article], { origin: ORIGIN, now: new Date(0) }));
    const doc = new DOMParser().parseFromString(xml, "application/xml");
    expect(doc.getElementsByTagName("parsererror")).toHaveLength(0);
    const urlset = doc.documentElement;
    expect(urlset.nodeName).toBe("urlset");
    expect(urlset.getAttribute("xmlns")).toBe("http://www.sitemaps.org/schemas/sitemap/0.9");
    expect(urlset.getAttribute("xmlns:xhtml")).toBe("http://www.w3.org/1999/xhtml");
    const urls = [...doc.getElementsByTagName("url")];
    expect(urls).toHaveLength(SITEMAP_PATHS.length * 2 + 1);
    for (const url of urls) {
      expect(url.getElementsByTagName("loc")[0]?.textContent).toMatch(/^https:\/\//);
      expect(url.getElementsByTagName("lastmod")[0]?.textContent).toMatch(/^\d{4}-\d\d-\d\dT/);
      const links = [...url.getElementsByTagName("xhtml:link")];
      expect(links.map((l) => l.getAttribute("hreflang")).sort()).toEqual([
        "en-CA",
        "fr-CA",
        "x-default",
      ]);
    }
    expect(xml).toContain("https://www.numo9.ca/fr/ressources/tps-notions");
    expect(xml.length).toBeLessThan(50 * 1024 * 1024); // the protocol's 50 MB limit
  });

  it("collects CMS articles with their translations; a CMS outage gives no article", async () => {
    const list = vi.fn(async (locale: string, page: number) =>
      page === 1
        ? {
            count: 1,
            page: 1,
            pages: 1,
            results: [
              {
                slug: locale === "fr-ca" ? "tps-notions" : "gst-basics",
                title: "",
                excerpt: "",
                author_name: "",
                topic: "",
                published_at: "2026-11-30T15:00:00Z",
                cover: null,
              },
            ],
          }
        : null,
    );
    const post = vi.fn(async (locale: string, slug: string) => ({
      slug,
      alternates: [
        locale === "fr-ca"
          ? { locale: "en-ca" as const, slug: "gst-basics" }
          : { locale: "fr-ca" as const, slug: "tps-notions" },
      ],
    }));
    const articles = await collectArticles({ list, post } as never);
    expect(articles).toEqual([
      { ...article },
      { segment: "fr", paths: article.paths, publishedAt: article.publishedAt },
    ]);
    const down = await collectArticles({
      list: async () => {
        throw new Error("down");
      },
      post,
    } as never);
    expect(down).toEqual([]);
    // the same article reached from both languages is listed once per language
    const entries = buildSitemap(articles, { origin: ORIGIN });
    // (French articles live under /fr/ressources/, X-03-T02)
    expect(entries.filter((e) => /\/(resources|ressources)\//.test(e.url))).toHaveLength(2);
  });
});

describe("legal pages in the sitemap only once published", () => {
  it("lists a legal page in the languages it is published in", async () => {
    const read = vi.fn(async (locale: string, slug: string) =>
      slug === "legal-cookies" && locale === "en-ca" ? ({ slug } as never) : null,
    );
    const legal = await collectLegal(read);
    expect(legal).toEqual([{ en: "/en/legal/cookies" }]);
    const entries = buildSitemap([], { origin: ORIGIN, legal });
    const cookies = entries.filter((e) => e.url.includes("/legal/"));
    expect(cookies.map((e) => e.url)).toEqual(["https://www.numo9.ca/en/legal/cookies"]);
    expect(cookies[0]!.alternates!.languages).toEqual({
      "en-CA": "https://www.numo9.ca/en/legal/cookies",
      "x-default": "https://www.numo9.ca/en/legal/cookies",
    });
  });
});

describe("canonical tags (Q-04-T05)", () => {
  it("a page's canonical is its own address in its language, without query", () => {
    expect(webAlternates("fr", "/pricing")?.canonical).toBe("/fr/tarifs");
    expect(webAlternates("en", "/")?.canonical).toBe("/en");
    const paths = articlePaths("fr", {
      slug: "tps-notions",
      alternates: [{ locale: "en-ca", slug: "gst-basics" }],
    });
    expect(paths).toEqual({ fr: "/fr/ressources/tps-notions", en: "/en/resources/gst-basics" });
    expect(alternatesFor("fr", paths)?.canonical).toBe("/fr/ressources/tps-notions");
    expect(alternatesFor("en", {})).toEqual({});
  });
});
