// @vitest-environment node
import { LEGAL_DOCS } from "../content/pages";
import { WEB_SEGMENTS, webPath, type WebSegment } from "../locale";
import {
  alternatesFor,
  articlePaths,
  cmsPagePaths,
  englishOnlyAlternates,
  webAlternates,
  type LocalePaths,
} from "./alternates";
import { checkHreflang, type PageTags } from "./hreflangCheck";
import { SITEMAP_PATHS } from "./sitemap";

/** X-03-T03 — hreflang validator: 0 errors over every page of the site, in both languages. */
function tags(
  segment: WebSegment,
  alternates: ReturnType<typeof alternatesFor>,
  indexable = true,
): PageTags {
  const canonical = alternates?.canonical as string;
  return {
    url: canonical,
    canonical,
    alternates: (alternates?.languages ?? {}) as Record<string, string>,
    indexable,
  };
}

function site(): PageTags[] {
  const pages: PageTags[] = [];
  for (const path of [...SITEMAP_PATHS, "/start/trial", "/start/accountant"]) {
    for (const segment of WEB_SEGMENTS) pages.push(tags(segment, webAlternates(segment, path)));
  }
  // legal pages: privacy published in both languages, terms in English only
  const privacy = { alternates: [{ locale: "fr-ca", slug: "legal-privacy" }] };
  const privacyFr = { alternates: [{ locale: "en-ca", slug: "legal-privacy" }] };
  pages.push(tags("en", alternatesFor("en", cmsPagePaths("en", "/legal/privacy", privacy))));
  pages.push(tags("fr", alternatesFor("fr", cmsPagePaths("fr", "/legal/privacy", privacyFr))));
  pages.push(
    tags("en", alternatesFor("en", cmsPagePaths("en", "/legal/terms", { alternates: [] }))),
  );
  pages.push({
    url: webPath("fr", "/legal/terms"),
    canonical: englishOnlyAlternates(webPath("en", "/legal/terms"))?.canonical as string,
    alternates: {},
    indexable: false,
  });
  // articles: one translated pair, one English-only
  const pair = (segment: WebSegment, slug: string, other: { locale: string; slug: string }) =>
    tags(segment, alternatesFor(segment, articlePaths(segment, { slug, alternates: [other] })));
  pages.push(pair("en", "gst-basics", { locale: "fr-ca", slug: "tps-notions" }));
  pages.push(pair("fr", "tps-notions", { locale: "en-ca", slug: "gst-basics" }));
  const only: LocalePaths = articlePaths("en", { slug: "year-end", alternates: [] });
  pages.push(tags("en", alternatesFor("en", only)));
  return pages;
}

describe("hreflang checker (X-03-T03)", () => {
  it("finds 0 errors on every page, both languages, with canonical tags", () => {
    const pages = site();
    expect(pages.length).toBeGreaterThan(30);
    expect(checkHreflang(pages)).toEqual([]);
    for (const page of pages.filter((p) => p.indexable)) {
      expect(page.canonical).toBe(page.url); // self-canonical on every indexable page
    }
    for (const doc of LEGAL_DOCS)
      expect(webPath("fr", `/legal/${doc}`)).toMatch(/^\/fr\/juridique\//);
  });

  it("reports what a validator would", () => {
    const en: PageTags = {
      url: "/en/pricing",
      canonical: "/en/pricing",
      alternates: { "en-CA": "/en/pricing", "fr-CA": "/fr/tarifs", "fr-FR": "/fr/tarifs" },
      indexable: true,
    };
    const fr: PageTags = {
      url: "/fr/tarifs",
      canonical: "/en/pricing",
      alternates: { "fr-CA": "/fr/tarifs", "x-default": "/fr/tarifs", "en-CA": "/en/demo" },
      indexable: true,
    };
    const hidden: PageTags = {
      url: "/fr/juridique/temoins",
      alternates: {},
      indexable: false,
    };
    const toHidden: PageTags = {
      url: "/en/legal/cookies",
      canonical: "/en/legal/cookies",
      alternates: {
        "en-CA": "/en/legal/cookies",
        "fr-CA": "/fr/juridique/temoins",
        "x-default": "/en/legal/cookies",
      },
      indexable: true,
    };
    const english: PageTags = {
      url: "/fr/pricing",
      alternates: {},
      indexable: false,
    };
    const errors = checkHreflang([en, fr, hidden, toHidden, english]);
    expect(errors).toEqual(
      expect.arrayContaining([
        '/en/pricing: unknown hreflang "fr-FR"',
        "/en/pricing: missing x-default",
        "/fr/tarifs: canonical /en/pricing is not the page itself",
        "/fr/tarifs: x-default should be /en/demo",
        "/en/legal/cookies: fr-CA → /fr/juridique/temoins is noindex",
        "/fr/pricing: not the localised address",
      ]),
    );
    expect(
      checkHreflang([
        {
          url: "/en/demo",
          canonical: "/en/demo",
          alternates: { "en-CA": "/en/demo", "fr-CA": "/fr/demo", "x-default": "/en/demo" },
          indexable: true,
        },
        {
          url: "/fr/demo",
          canonical: "/fr/demo",
          alternates: { "fr-CA": "/fr/demo", "x-default": "/fr/demo" },
          indexable: true,
        },
      ]),
    ).toEqual(["/en/demo: /fr/demo does not link back (not reciprocal)"]);
  });

  it("an English-only page at its French address: canonical → English, no hreflang", () => {
    expect(englishOnlyAlternates("/en/legal/terms")).toEqual({ canonical: "/en/legal/terms" });
    expect(cmsPagePaths("fr", "/legal/terms", null)).toEqual({});
    expect(
      cmsPagePaths("en", "/legal/privacy", { alternates: [{ locale: "fr-ca", slug: "x" }] }),
    ).toEqual({ en: "/en/legal/privacy", fr: "/fr/juridique/confidentialite" });
  });
});
