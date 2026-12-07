// @vitest-environment node
import { NextRequest } from "next/server";

import robots from "@/app/robots";
import { middleware } from "@/middleware";

import { absoluteUrl, indexable, robotsHeader, siteEnv, siteUrl, verification } from "./site";

/** Q-04-T04 — robots.txt per environment; staging not indexable (automated check). */
describe("robots per environment (Q-04-T04)", () => {
  afterEach(() => vi.unstubAllEnvs());

  it("only production is indexable", () => {
    expect(siteEnv("production")).toBe("production");
    expect(siteEnv(" Staging ")).toBe("staging");
    expect(siteEnv(undefined)).toBe("development");
    expect(siteEnv("prod")).toBe("development"); // a typo never opens the site to crawlers
    expect(indexable("production")).toBe(true);
    expect(indexable("staging")).toBe(false);
  });

  it("staging robots.txt disallows everything and names no sitemap", () => {
    vi.stubEnv("NUMO9_SITE_ENV", "staging");
    expect(robots()).toEqual({ rules: [{ userAgent: "*", disallow: "/" }] });
  });

  it("production robots.txt allows the website, keeps crawlers out of the app, names the sitemaps", () => {
    vi.stubEnv("NUMO9_SITE_ENV", "production");
    vi.stubEnv("NUMO9_SITE_URL", "https://www.numo9.ca/");
    const file = robots();
    const [rule] = file.rules as { allow: string; disallow: string[] }[];
    expect(rule!.allow).toBe("/");
    for (const path of ["/o/", "/console", "/api/", "/pay/", "/login"]) {
      expect(rule!.disallow).toContain(path);
    }
    expect(rule!.disallow.some((p) => p.startsWith("/en") || p.startsWith("/fr"))).toBe(false);
    // one sitemap per language (X-03-T04)
    expect(file.sitemap).toEqual([
      "https://www.numo9.ca/sitemaps/en-ca.xml",
      "https://www.numo9.ca/sitemaps/fr-ca.xml",
    ]);
  });

  it("X-Robots-Tag: noindex everywhere on staging; app pages only in production", () => {
    expect(robotsHeader("/en/pricing", "staging")).toBe("noindex, nofollow");
    expect(robotsHeader("/login", "development")).toBe("noindex, nofollow");
    expect(robotsHeader("/en/pricing", "production")).toBeNull();
    expect(robotsHeader("/fr", "production")).toBeNull();
    expect(robotsHeader("/developers/reference", "production")).toBeNull();
    expect(robotsHeader("/o/acme/home", "production")).toBe("noindex");
    expect(robotsHeader("/english", "production")).toBe("noindex");
  });

  it("the middleware sends it", () => {
    vi.stubEnv("NUMO9_SITE_ENV", "staging");
    expect(middleware(new NextRequest("http://localhost/en")).headers.get("X-Robots-Tag")).toBe(
      "noindex, nofollow",
    );
    vi.stubEnv("NUMO9_SITE_ENV", "production");
    expect(
      middleware(new NextRequest("http://localhost/en")).headers.get("X-Robots-Tag"),
    ).toBeNull();
    expect(
      middleware(new NextRequest("http://localhost/o/acme/home")).headers.get("X-Robots-Tag"),
    ).toBe("noindex");
  });

  it("site URL: an http(s) origin, else localhost", () => {
    expect(siteUrl("https://www.numo9.ca/")).toBe("https://www.numo9.ca");
    expect(siteUrl("ftp://x")).toBe("http://localhost:3000");
    expect(siteUrl("")).toBe("http://localhost:3000");
    expect(absoluteUrl("en/pricing", "https://www.numo9.ca")).toBe(
      "https://www.numo9.ca/en/pricing",
    );
  });
});

describe("search engine verification (Q-04-T10)", () => {
  it("only production carries the ownership tags", () => {
    expect(verification("staging", "g-token", "b-token")).toBeUndefined();
    expect(verification("production", "g-token", "b-token")).toEqual({
      google: "g-token",
      other: { "msvalidate.01": "b-token" },
    });
    expect(verification("production", " ", undefined)).toBeUndefined();
    expect(verification("production", undefined, "b")).toEqual({ other: { "msvalidate.01": "b" } });
  });
});
