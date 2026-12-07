import { resolveWebRedirect, webHosts } from "./redirects";

const WEB = { host: "www.numo9.example", webHosts: ["numo9.example", "www.numo9.example"] };

describe("website redirects (Q-01-T20)", () => {
  it("normalises locale aliases on any host (301)", () => {
    expect(resolveWebRedirect("/EN/pricing")).toEqual({ location: "/en/pricing", status: 301 });
    expect(resolveWebRedirect("/en-ca")).toEqual({ location: "/en", status: 301 });
    expect(resolveWebRedirect("/fr_CA/demo")).toEqual({ location: "/fr/demo", status: 301 });
    expect(resolveWebRedirect("/en/pricing")).toBeNull();
    expect(resolveWebRedirect("/fr")).toBeNull();
    expect(resolveWebRedirect("/enterprise")).toBeNull();
  });

  it("on the website host the root goes to the browser's language (307, never cached)", () => {
    expect(resolveWebRedirect("/", WEB)).toEqual({ location: "/en", status: 307 });
    expect(resolveWebRedirect("/", { ...WEB, acceptLanguage: "fr-CA,fr;q=0.9" })).toEqual({
      location: "/fr",
      status: 307,
    });
    expect(
      resolveWebRedirect("/", { ...WEB, cookie: "fr-CA", acceptLanguage: "en" })?.location,
    ).toBe("/fr");
    expect(resolveWebRedirect("/", { ...WEB, host: "www.numo9.example:443" })?.location).toBe(
      "/en",
    );
  });

  it("legacy marketing paths land in the locale tree; French aliases are permanent", () => {
    expect(resolveWebRedirect("/pricing", WEB)).toEqual({ location: "/en/pricing", status: 307 });
    expect(resolveWebRedirect("/Plans/", WEB)).toEqual({ location: "/en/pricing", status: 307 });
    expect(resolveWebRedirect("/tarifs", WEB)).toEqual({ location: "/fr/tarifs", status: 301 });
    expect(resolveWebRedirect("/free-trial", WEB)?.location).toBe("/en/start/trial");
    expect(resolveWebRedirect("/products/payroll", WEB)?.location).toBe("/en/products/payroll");
    expect(resolveWebRedirect("/terms", WEB)?.location).toBe("/en/legal/terms");
    expect(resolveWebRedirect("/accountants", { ...WEB, acceptLanguage: "fr" })?.location).toBe(
      "/fr/comptables",
    );
  });

  it("does nothing on the app host or for unknown paths, and never echoes unsafe input", () => {
    expect(
      resolveWebRedirect("/", { host: "app.numo9.example", webHosts: WEB.webHosts }),
    ).toBeNull();
    expect(
      resolveWebRedirect("/pricing", { host: "app.numo9.example", webHosts: WEB.webHosts }),
    ).toBeNull();
    expect(resolveWebRedirect("/pricing")).toBeNull();
    expect(resolveWebRedirect("/o/acme/home", WEB)).toBeNull();
    expect(resolveWebRedirect("/products/%2F%2Fevil.example", WEB)).toBeNull();
    expect(resolveWebRedirect("/EN/..%2F..", WEB)).toBeNull();
  });

  it("sends a page spelt in the other language's slugs to its canonical address (X-03-T02)", () => {
    expect(resolveWebRedirect("/fr/pricing")).toEqual({ location: "/fr/tarifs", status: 301 });
    expect(resolveWebRedirect("/fr/products/payroll")?.location).toBe("/fr/produits/paie");
    expect(resolveWebRedirect("/fr/start/trial")?.location).toBe("/fr/commencer/essai");
    expect(resolveWebRedirect("/en/produits/paie")?.location).toBe("/en/products/payroll");
    expect(resolveWebRedirect("/fr/tarifs")).toBeNull();
    expect(resolveWebRedirect("/fr/ressources/tps-notions")).toBeNull();
    expect(resolveWebRedirect("/fr/resources/tps-notions")?.location).toBe(
      "/fr/ressources/tps-notions",
    );
    expect(resolveWebRedirect("/products/payroll", { ...WEB, acceptLanguage: "fr" })).toEqual({
      location: "/fr/produits/paie",
      status: 307,
    });
  });

  it("reads the website hosts from NUMO9_WEB_HOSTS", () => {
    expect(webHosts(" numo9.ca, WWW.numo9.ca ,")).toEqual(["numo9.ca", "www.numo9.ca"]);
    expect(webHosts(undefined)).toEqual([]);
  });
});
