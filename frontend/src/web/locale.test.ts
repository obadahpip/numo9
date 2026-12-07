import {
  canonicalWebPath,
  FR_PAGE_SLUGS,
  FR_SECTION_SLUGS,
  internalPath,
  isWebSegment,
  localisePath,
  pathWithoutLocale,
  segmentForLocale,
  segmentOfPath,
  switchLocalePath,
  webLocaleForPath,
  webPath,
} from "./locale";

describe("website locale routing (Q-01-T05)", () => {
  it("recognises only the /en and /fr prefixes", () => {
    expect(segmentOfPath("/en")).toBe("en");
    expect(segmentOfPath("/fr/tarifs")).toBe("fr");
    expect(segmentOfPath("/enterprise")).toBeNull();
    expect(segmentOfPath("/o/acme/home")).toBeNull();
    expect(segmentOfPath("/")).toBeNull();
    expect(isWebSegment("fr")).toBe(true);
    expect(isWebSegment("de")).toBe(false);
  });

  it("maps the prefix to the catalogue locale; pseudo-locale only for English when enabled", () => {
    expect(webLocaleForPath("/en/pricing")).toBe("en-CA");
    expect(webLocaleForPath("/fr")).toBe("fr-CA");
    expect(webLocaleForPath("/login")).toBeNull();
    expect(webLocaleForPath("/en", { cookie: "en-XA", pseudo: true })).toBe("en-XA");
    expect(webLocaleForPath("/en", { cookie: "en-XA", pseudo: false })).toBe("en-CA");
    expect(webLocaleForPath("/fr", { cookie: "en-XA", pseudo: true })).toBe("fr-CA");
    // the cookie never overrides the URL language otherwise
    expect(webLocaleForPath("/en", { cookie: "fr-CA", pseudo: true })).toBe("en-CA");
  });

  it("builds and switches website paths", () => {
    expect(webPath("en")).toBe("/en");
    expect(webPath("fr", "/pricing")).toBe("/fr/tarifs");
    expect(webPath("en", "products/tax")).toBe("/en/products/tax");
    expect(switchLocalePath("/en/pricing", "fr")).toBe("/fr/tarifs");
    expect(switchLocalePath("/fr", "en")).toBe("/en");
    expect(switchLocalePath("/login", "fr")).toBe("/fr");
    expect(pathWithoutLocale("/fr/produits/taxes")).toBe("/products/tax");
    expect(pathWithoutLocale("/en")).toBe("/");
    expect(segmentForLocale("fr-CA")).toBe("fr");
  });

  it("localises French slugs and maps them back to the internal route (X-03-T02)", () => {
    expect(webPath("fr", "/products/payroll")).toBe("/fr/produits/paie");
    expect(webPath("fr", "/products/finance")).toBe("/fr/produits/finance");
    expect(webPath("fr", "/legal/terms")).toBe("/fr/juridique/conditions-utilisation");
    expect(webPath("fr", "/start/trial?package=growth")).toBe("/fr/commencer/essai?package=growth");
    expect(webPath("fr", "/resources/tps-notions")).toBe("/fr/ressources/tps-notions");
    expect(webPath("fr", "/about")).toBe("/fr/a-propos");
    expect(webPath("fr", "/demo")).toBe("/fr/demo");
    expect(webPath("fr", "/tarifs")).toBe("/fr/tarifs"); // idempotent
    expect(webPath("en", "/tarifs")).toBe("/en/pricing");
    expect(localisePath("fr", "/accountants")).toBe("/comptables");
    expect(internalPath("/juridique/temoins")).toBe("/legal/cookies");
    expect(internalPath("/ressources/gst-basics")).toBe("/resources/gst-basics");
    expect(switchLocalePath("/fr/produits/paie?x=1", "en")).toBe("/en/products/payroll?x=1");
    expect(switchLocalePath("/fr/pricing", "en")).toBe("/en/pricing"); // internal spelling too
    expect(canonicalWebPath("/fr/pricing")).toBe("/fr/tarifs");
    expect(canonicalWebPath("/fr/tarifs")).toBeNull();
    expect(canonicalWebPath("/fr/tarifs/")).toBeNull();
    expect(canonicalWebPath("/login")).toBeNull();
  });

  it("gives every French slug one English page and no two pages the same address", () => {
    const sections = Object.values(FR_SECTION_SLUGS);
    expect(new Set(sections).size).toBe(sections.length);
    for (const [section, pages] of Object.entries(FR_PAGE_SLUGS)) {
      const slugs = Object.values(pages);
      expect(new Set(slugs).size).toBe(slugs.length);
      for (const [en, fr] of Object.entries(pages)) {
        expect(internalPath(webPath("fr", `/${section}/${en}`).slice(3))).toBe(`/${section}/${en}`);
        expect(fr).toMatch(/^[a-z0-9]+(?:-[a-z0-9]+)*$/);
      }
    }
    expect(segmentForLocale("en-XA")).toBe("en");
  });
});
