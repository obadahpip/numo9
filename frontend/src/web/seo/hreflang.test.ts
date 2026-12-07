// @vitest-environment node
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

import { alternatesFor, articlePaths, hreflangs, samePaths, webAlternates } from "./alternates";

/** Q-04-T06 — hreflang en-CA / fr-CA / x-default on every page (automated check). */
const PAGES_DIR = join(__dirname, "../../app/(web)/[locale]");

function pageFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return pageFiles(path);
    return name === "page.tsx" ? [path] : [];
  });
}

describe("hreflang (Q-04-T06)", () => {
  it("every page declares en-CA, fr-CA and x-default, the same set in both languages", () => {
    const en = webAlternates("en", "/pricing");
    const fr = webAlternates("fr", "/pricing");
    expect(en?.languages).toEqual({
      "en-CA": "/en/pricing",
      "fr-CA": "/fr/tarifs",
      "x-default": "/en/pricing",
    });
    expect(fr?.languages).toEqual(en?.languages); // reciprocal return links
    expect(fr?.canonical).toBe("/fr/tarifs"); // self-reference = canonical
  });

  it("articles with different slugs per language link to each other", () => {
    const fr = alternatesFor(
      "fr",
      articlePaths("fr", {
        slug: "tps-notions",
        alternates: [{ locale: "en-ca", slug: "gst-basics" }],
      }),
    );
    expect(fr?.languages).toEqual({
      "en-CA": "/en/resources/gst-basics",
      "fr-CA": "/fr/ressources/tps-notions",
      "x-default": "/en/resources/gst-basics",
    });
  });

  it("an article only in French has fr-CA and x-default → itself", () => {
    expect(hreflangs({ fr: "/fr/ressources/seulement" })).toEqual({
      "fr-CA": "/fr/ressources/seulement",
      "x-default": "/fr/ressources/seulement",
    });
    expect(hreflangs(samePaths("/"))["x-default"]).toBe("/en");
  });

  it("every website page sets its alternates in generateMetadata", () => {
    const missing = pageFiles(PAGES_DIR)
      .filter((file) => !file.includes("[...missing]")) // the 404 catch-all is never indexed
      .filter((file) => {
        const source = readFileSync(file, "utf8");
        return !(
          source.includes("export async function generateMetadata") &&
          /alternates:[\s\S]{0,240}?(webAlternates|alternatesFor)\(/.test(source)
        );
      })
      .map((file) => relative(PAGES_DIR, file));
    expect(missing).toEqual([]);
    expect(pageFiles(PAGES_DIR).length).toBeGreaterThanOrEqual(14);
  });
});
