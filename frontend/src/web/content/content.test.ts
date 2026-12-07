import { describe, expect, it, vi } from "vitest";

import { cmsPageFixture } from "@/website/cms/fixtures";
import type { CmsPage } from "@/website/cms/types";

import { createCmsContent } from "./cms";
import { contentSource, registerContentSource, staticContent } from "./index";
import { localizeHref, localizeHtml, localizePage } from "./links";
import {
  cmsLocaleOf,
  isLegalDoc,
  isProductCode,
  legalSlug,
  productSlug,
  webPathOfCmsPage,
} from "./pages";

/** Q-01-T10 — the website reads its pages from the CMS through the content seam. */
describe("CMS page ↔ website address", () => {
  it("maps the five product pages, legal pages, About and Contact", () => {
    expect(productSlug("payroll")).toBe("products-payroll");
    expect(legalSlug("acceptable-use")).toBe("legal-acceptable-use");
    expect(webPathOfCmsPage("en-ca", "products-payroll")).toBe("/en/products/payroll");
    expect(webPathOfCmsPage("fr-ca", "products-tax")).toBe("/fr/produits/taxes");
    expect(webPathOfCmsPage("en-ca", "legal-privacy")).toBe("/en/legal/privacy");
    expect(webPathOfCmsPage("en-ca", "about")).toBe("/en/about");
    expect(webPathOfCmsPage("en-ca", "contact")).toBe("/en/contact");
    expect(webPathOfCmsPage("en-ca", "pricing")).toBeNull();
    expect(cmsLocaleOf("fr")).toBe("fr-ca");
    expect(isProductCode("finance") && !isProductCode("practice")).toBe(true);
    expect(isLegalDoc("cookies") && !isLegalDoc("refunds")).toBe(true);
  });
});

describe("CMS links in the website's language tree", () => {
  it("rewrites site paths, the trial aliases, keeps app / external / anchors", () => {
    expect(localizeHref("/pricing", "fr")).toBe("/fr/tarifs");
    expect(localizeHref("/products/tax?x=1#faq", "en")).toBe("/en/products/tax?x=1#faq");
    expect(localizeHref("/signup", "fr")).toBe("/fr/commencer/essai");
    expect(localizeHref("/free-trial/", "en")).toBe("/en/start/trial");
    expect(localizeHref("/", "fr")).toBe("/fr");
    expect(localizeHref("/en/demo", "fr")).toBe("/en/demo");
    expect(localizeHref("/login", "en")).toBe("/login");
    expect(localizeHref("/o/acme/home", "en")).toBe("/o/acme/home");
    expect(localizeHref("https://cra-arc.gc.ca", "en")).toBe("https://cra-arc.gc.ca");
    expect(localizeHref("//evil.example/pricing", "en")).toBe("//evil.example/pricing");
    expect(localizeHref("mailto:hello@numo9.example", "en")).toBe("mailto:hello@numo9.example");
    expect(localizeHref("#section", "en")).toBe("#section");
  });

  it("rewrites every link of every block type, rich text included", () => {
    const page = cmsPageFixture({
      blocks: [
        {
          id: "hero-1",
          type: "hero",
          data: {
            heading: "H",
            primary_cta: { label: "Trial", href: "/signup" },
            secondary_cta: { label: "Packages", href: "/pricing" },
          },
        },
        {
          id: "grid-1",
          type: "feature_grid",
          data: {
            items: [{ title: "T", body: "B", link: { label: "Tax", href: "/products/tax" } }],
          },
        },
        {
          id: "ph-1",
          type: "product_highlight",
          data: { product: "tax", heading: "H", link: { label: "Demo", href: "/demo" } },
        },
        { id: "rt-1", type: "rich_text", data: { html: '<p><a href="/contact">Write</a></p>' } },
        {
          id: "faq-1",
          type: "faq",
          data: {
            source: "inline",
            items: [{ question: "Q", answer: '<p><a href="/legal/privacy">Privacy</a></p>' }],
          },
        },
        {
          id: "cta-1",
          type: "cta",
          data: { heading: "C", primary_cta: { label: "Go", href: "/accountants" } },
        },
      ],
    });
    const html = JSON.stringify(localizePage(page, "fr").blocks);
    for (const href of [
      "/fr/commencer/essai",
      "/fr/tarifs",
      "/fr/produits/taxes",
      "/fr/demo",
      '\\"/fr/contact\\"',
      '\\"/fr/juridique/confidentialite\\"',
      "/fr/comptables",
    ]) {
      expect(html).toContain(href);
    }
    expect(localizeHtml('<a href="https://x.example/pricing">x</a>', "fr")).toBe(
      '<a href="https://x.example/pricing">x</a>',
    );
  });
});

describe("CMS content source", () => {
  it("loads the page in the page's language and localises it", async () => {
    const load = vi.fn(async (locale: string, slug: string): Promise<CmsPage | null> =>
      cmsPageFixture({ locale: locale as CmsPage["locale"], slug, key: slug }),
    );
    const page = await createCmsContent({ page: load }).page("fr", "products-payroll");
    expect(load).toHaveBeenCalledWith("fr-ca", "products-payroll");
    expect(page?.blocks[0]).toMatchObject({
      data: { primary_cta: { href: "/fr/commencer/essai" } },
    });
  });

  it("no page, or a CMS that can't be reached → null (the page shows its fallback)", async () => {
    expect(await createCmsContent({ page: async () => null }).page("en", "about")).toBeNull();
    const fail = async (): Promise<never> => {
      throw new TypeError("fetch failed");
    };
    const down = createCmsContent({ page: fail, posts: fail, post: fail });
    expect(await down.page("en", "about")).toBeNull();
    expect(await down.testimonials("en")).toEqual([]);
    expect(await down.posts("en", 1)).toBeNull();
    expect(await down.post("en", "x")).toBeNull();
  });

  it("registering the CMS source replaces the static one", async () => {
    expect(contentSource()).toBe(staticContent);
    await import("./register");
    expect(contentSource()).not.toBe(staticContent);
    registerContentSource(staticContent);
  });
});
