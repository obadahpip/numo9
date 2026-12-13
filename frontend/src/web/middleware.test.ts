import { NextRequest } from "next/server";

import { middleware } from "@/middleware";

const LOCALE = "x-middleware-request-x-numo9-locale";

describe("middleware: website locale header (Q-01-T05)", () => {
  it("passes the URL language of website pages to the i18n request config", () => {
    expect(middleware(new NextRequest("http://localhost/en")).headers.get(LOCALE)).toBe("en-CA");
    expect(middleware(new NextRequest("http://localhost/fr/tarifs")).headers.get(LOCALE)).toBe(
      "fr-CA",
    );
  });

  it("sets nothing on app pages, and drops a client-sent value", () => {
    const spoofed = new NextRequest("http://localhost/o/acme/home", {
      headers: { "x-numo9-locale": "fr-CA" },
    });
    expect(middleware(spoofed).headers.get(LOCALE)).toBeNull();
    const web = new NextRequest("http://localhost/en", { headers: { "x-numo9-locale": "fr-CA" } });
    expect(middleware(web).headers.get(LOCALE)).toBe("en-CA");
  });

  it("uses the pseudo-locale on English pages when chosen and enabled", () => {
    const request = new NextRequest("http://localhost/en/pricing", {
      headers: { cookie: "numo9_locale=en-XA" },
    });
    expect(middleware(request).headers.get(LOCALE)).toBe("en-XA"); // NODE_ENV=test: enabled
  });

  it("keeps the CSP nonce on website pages", () => {
    const response = middleware(new NextRequest("http://localhost/en"));
    expect(response.headers.get("x-middleware-request-x-nonce")).toBeTruthy();
  });
});

describe("middleware: website redirects (Q-01-T20)", () => {
  const original = process.env.NUMO9_WEB_HOSTS;
  afterEach(() => {
    process.env.NUMO9_WEB_HOSTS = original;
  });

  it("sends the website host's root to the browser's language and keeps the app's root", () => {
    process.env.NUMO9_WEB_HOSTS = "www.numo9.example";
    const web = middleware(
      new NextRequest("http://www.numo9.example/", { headers: { "accept-language": "fr-CA" } }),
    );
    expect(web.status).toBe(307);
    expect(web.headers.get("location")).toBe("http://www.numo9.example/fr");
    const app = middleware(new NextRequest("http://app.numo9.example/"));
    expect(app.headers.get("location")).toBeNull();
  });

  it("normalises locale aliases on any host", () => {
    const response = middleware(new NextRequest("http://localhost/EN-CA/pricing?x=1"));
    expect(response.status).toBe(301);
    expect(response.headers.get("location")).toBe("http://localhost/en/pricing?x=1");
  });
});

describe("middleware: localised French slugs (X-03-T02)", () => {
  it("serves /fr/tarifs from the pricing route; the address bar keeps the French slug", () => {
    const response = middleware(new NextRequest("http://localhost/fr/tarifs?x=1"));
    expect(response.status).toBe(200);
    expect(response.headers.get("x-middleware-rewrite")).toBe("http://localhost/fr/pricing?x=1");
    expect(response.headers.get("x-middleware-request-x-numo9-path")).toBe("/fr/pricing");
    const product = middleware(new NextRequest("http://localhost/fr/produits/paie"));
    expect(product.headers.get("x-middleware-rewrite")).toBe(
      "http://localhost/fr/products/payroll",
    );
  });

  it("sends the English spelling of a French page to its French address (301)", () => {
    const response = middleware(new NextRequest("http://localhost/fr/pricing?x=1"));
    expect(response.status).toBe(301);
    expect(response.headers.get("location")).toBe("http://localhost/fr/tarifs?x=1");
    const legal = middleware(new NextRequest("http://localhost/fr/legal/privacy"));
    expect(legal.headers.get("location")).toBe("http://localhost/fr/juridique/confidentialite");
    const english = middleware(new NextRequest("http://localhost/en/tarifs"));
    expect(english.headers.get("location")).toBe("http://localhost/en/pricing");
    // one hop from a locale alias too
    const alias = middleware(new NextRequest("http://localhost/FR-CA/pricing"));
    expect(alias.headers.get("location")).toBe("http://localhost/fr/tarifs");
  });

  it("leaves English pages, shared slugs and app paths alone", () => {
    for (const path of ["/en/pricing", "/fr/demo", "/fr/contact", "/fr", "/o/acme/home"]) {
      const response = middleware(new NextRequest(`http://localhost${path}`));
      expect(response.headers.get("location")).toBeNull();
      expect(response.headers.get("x-middleware-rewrite")).toBeNull();
    }
  });
});

describe("middleware: no redirect loop on localised slugs (Q-01-T23)", () => {
  it("marks its rewrite, and the proxied second pass serves the route instead of redirecting", () => {
    const first = middleware(new NextRequest("http://localhost/fr/tarifs"));
    expect(first.headers.get("x-middleware-rewrite")).toBe("http://localhost/fr/pricing");
    expect(first.headers.get("x-middleware-request-x-numo9-rewritten")).toBe("/fr/pricing");
    // Next.js proxies a rewrite whose origin isn't its own (127.0.0.1 vs localhost): middleware
    // runs again on the internal route with the forwarded request headers.
    const second = middleware(
      new NextRequest("http://localhost/fr/pricing", {
        headers: { "x-numo9-rewritten": "/fr/pricing" },
      }),
    );
    expect(second.status).toBe(200);
    expect(second.headers.get("location")).toBeNull();
    expect(second.headers.get("x-middleware-next")).toBe("1");
    const nested = middleware(new NextRequest("http://localhost/fr/produits/paie"));
    expect(nested.headers.get("x-middleware-request-x-numo9-rewritten")).toBe(
      "/fr/products/payroll",
    );
  });

  it("still redirects the English spelling typed by a visitor, even with a stale marker", () => {
    const typed = middleware(new NextRequest("http://localhost/fr/pricing"));
    expect(typed.status).toBe(301);
    expect(typed.headers.get("location")).toBe("http://localhost/fr/tarifs");
    const other = middleware(
      new NextRequest("http://localhost/fr/pricing", {
        headers: { "x-numo9-rewritten": "/fr/products" },
      }),
    );
    expect(other.status).toBe(301);
  });

  it("drops a client-sent marker on pages it doesn't rewrite", () => {
    const response = middleware(
      new NextRequest("http://localhost/en/pricing", {
        headers: { "x-numo9-rewritten": "/en/pricing" },
      }),
    );
    expect(response.headers.get("x-middleware-request-x-numo9-rewritten")).toBeNull();
  });
});
