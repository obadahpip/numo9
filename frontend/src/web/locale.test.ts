import {
  isWebSegment,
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
    expect(segmentOfPath("/fr/pricing")).toBe("fr");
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
    expect(webPath("fr", "/pricing")).toBe("/fr/pricing");
    expect(webPath("en", "products/tax")).toBe("/en/products/tax");
    expect(switchLocalePath("/en/pricing", "fr")).toBe("/fr/pricing");
    expect(switchLocalePath("/fr", "en")).toBe("/en");
    expect(switchLocalePath("/login", "fr")).toBe("/fr");
    expect(pathWithoutLocale("/fr/products/tax")).toBe("/products/tax");
    expect(pathWithoutLocale("/en")).toBe("/");
    expect(segmentForLocale("fr-CA")).toBe("fr");
    expect(segmentForLocale("en-XA")).toBe("en");
  });
});
