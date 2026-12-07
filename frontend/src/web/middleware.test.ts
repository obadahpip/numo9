import { NextRequest } from "next/server";

import { middleware } from "@/middleware";

const LOCALE = "x-middleware-request-x-numo9-locale";

describe("middleware: website locale header (Q-01-T05)", () => {
  it("passes the URL language of website pages to the i18n request config", () => {
    expect(middleware(new NextRequest("http://localhost/en")).headers.get(LOCALE)).toBe("en-CA");
    expect(middleware(new NextRequest("http://localhost/fr/pricing")).headers.get(LOCALE)).toBe(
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
