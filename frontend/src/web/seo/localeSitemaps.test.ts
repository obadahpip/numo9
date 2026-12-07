import { resolveSitemap } from "next/dist/build/webpack/loaders/metadata/resolve-route-data";

import { GET } from "@/app/sitemaps/[file]/route";

import { articlePaths } from "./alternates";
import { buildSitemap, localeSitemap, SITEMAP_FILES, SITEMAP_PATHS, sitemapFile } from "./sitemap";

vi.mock("@/website/cms/api", () => ({
  fetchBlogList: vi.fn(async () => {
    throw new Error("CMS down");
  }),
  fetchBlogPost: vi.fn(async () => null),
  fetchPublishedPage: vi.fn(async (locale: string, slug: string) =>
    slug === "legal-privacy" || (slug === "legal-terms" && locale === "en-ca")
      ? { alternates: [] }
      : null,
  ),
}));

/** X-03-T04 — one sitemap per language; English-only pages are not in the French one. */
const ORIGIN = "https://www.numo9.ca";

function sample() {
  const legal = [
    { en: "/en/legal/privacy", fr: "/fr/juridique/confidentialite" },
    { en: "/en/legal/terms" }, // English only
  ];
  const pair = {
    segment: "en" as const,
    paths: articlePaths("en", {
      slug: "gst-basics",
      alternates: [{ locale: "fr-ca", slug: "tps-notions" }],
    }),
    publishedAt: "2026-11-30T15:00:00Z",
  };
  const englishOnly = {
    segment: "en" as const,
    paths: articlePaths("en", { slug: "year-end", alternates: [] }),
    publishedAt: null,
  };
  return buildSitemap([pair, { ...pair, segment: "fr" }, englishOnly], { origin: ORIGIN, legal });
}

function parse(xml: string): Document {
  const doc = new DOMParser().parseFromString(xml, "application/xml");
  expect(doc.getElementsByTagName("parsererror")).toHaveLength(0);
  expect(doc.documentElement.nodeName).toBe("urlset");
  expect(doc.documentElement.getAttribute("xmlns")).toBe(
    "http://www.sitemaps.org/schemas/sitemap/0.9",
  );
  return doc;
}

const locs = (doc: Document) =>
  [...doc.getElementsByTagName("loc")].map((l) => l.textContent ?? "");

describe("locale-aware sitemaps (X-03-T04)", () => {
  it("splits the site by language; English-only pages stay out of the French sitemap", () => {
    const all = sample();
    const en = localeSitemap("en", all, ORIGIN).map((e) => e.url);
    const fr = localeSitemap("fr", all, ORIGIN).map((e) => e.url);
    expect(en.length + fr.length).toBe(all.length);
    expect(en.every((u) => u === `${ORIGIN}/en` || u.startsWith(`${ORIGIN}/en/`))).toBe(true);
    expect(fr.every((u) => u === `${ORIGIN}/fr` || u.startsWith(`${ORIGIN}/fr/`))).toBe(true);
    expect(en).toContain(`${ORIGIN}/en/legal/terms`);
    expect(en).toContain(`${ORIGIN}/en/resources/year-end`);
    expect(fr.some((u) => u.includes("terms") || u.includes("conditions"))).toBe(false);
    expect(fr.some((u) => u.includes("year-end"))).toBe(false);
    expect(fr).toContain(`${ORIGIN}/fr/juridique/confidentialite`);
    expect(fr).toContain(`${ORIGIN}/fr/ressources/tps-notions`);
    expect(fr).toContain(`${ORIGIN}/fr/tarifs`);
    expect(fr).toHaveLength(SITEMAP_PATHS.length + 2);
  });

  it("both sitemaps are valid sitemap XML with hreflang alternates", () => {
    for (const segment of ["en", "fr"] as const) {
      const doc = parse(resolveSitemap(localeSitemap(segment, sample(), ORIGIN)));
      const urls = [...doc.getElementsByTagName("url")];
      expect(urls.length).toBeGreaterThan(SITEMAP_PATHS.length);
      for (const url of urls) {
        const loc = url.getElementsByTagName("loc")[0]?.textContent ?? "";
        const links = [...url.getElementsByTagName("xhtml:link")];
        const own = links.find(
          (l) => l.getAttribute("hreflang") === (segment === "fr" ? "fr-CA" : "en-CA"),
        );
        expect(own?.getAttribute("href")).toBe(loc); // self-reference
        expect(links.some((l) => l.getAttribute("hreflang") === "x-default")).toBe(true);
      }
    }
  });

  it("serves /sitemaps/en-ca.xml and /sitemaps/fr-ca.xml; other names are 404", async () => {
    expect(SITEMAP_FILES).toEqual({ "en-ca.xml": "en", "fr-ca.xml": "fr" });
    expect(sitemapFile("fr")).toBe("/sitemaps/fr-ca.xml");
    const call = (file: string) =>
      GET(new Request(`http://x/sitemaps/${file}`), { params: Promise.resolve({ file }) });
    const fr = await call("fr-ca.xml");
    expect(fr.status).toBe(200);
    expect(fr.headers.get("content-type")).toBe("application/xml");
    const frLocs = locs(parse(await fr.text()));
    expect(frLocs.some((u) => u.endsWith("/fr/juridique/confidentialite"))).toBe(true);
    expect(frLocs.some((u) => u.includes("conditions-utilisation"))).toBe(false); // English only
    expect(frLocs.every((u) => /\/fr(\/|$)/.test(new URL(u).pathname))).toBe(true);
    const en = locs(parse(await (await call("en-ca.xml")).text()));
    expect(en.some((u) => u.endsWith("/en/legal/terms"))).toBe(true);
    expect((await call("de-de.xml")).status).toBe(404);
    expect((await call("sitemap.xml")).status).toBe(404);
  });
});
