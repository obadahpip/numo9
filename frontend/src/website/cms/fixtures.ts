import type { CmsPage } from "./types";

/** A published CMS page as the public content API answers it (tests and stories). */
export function cmsPageFixture(overrides: Partial<CmsPage> = {}): CmsPage {
  return {
    key: "pricing",
    kind: "standard",
    locale: "en-ca",
    slug: "pricing",
    title: "Pricing",
    meta_title: "Pricing",
    meta_description: "Packages for every business",
    blocks: [
      {
        id: "hero-1",
        type: "hero",
        data: {
          heading: "Numbers build a brighter tomorrow",
          primary_cta: { label: "Start free trial", href: "/signup" },
        },
      },
    ],
    version: 1,
    published_at: "2026-12-06T15:00:00+00:00",
    alternates: [{ locale: "fr-ca", slug: "tarifs" }],
    media: {},
    faq_topics: {},
    ...overrides,
  };
}
