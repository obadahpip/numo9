/**
 * hreflang / canonical checker (X-03-T03) — the rules a validator applies to the website's
 * `<link rel="alternate" hreflang>` and `<link rel="canonical">` tags, as a pure function so the
 * unit tests run it over every page's metadata and the Playwright check over rendered pages:
 *
 * 1. only `en-CA`, `fr-CA` and `x-default`; each target in its own language tree (`/en`, `/fr`);
 * 2. an indexable page lists itself (self-reference) and its canonical is its own address;
 * 3. `x-default` is present and is the English page (or the only language);
 * 4. reciprocity: every alternate that was checked lists this page back under its language;
 * 5. no alternate points at a page that is not indexable;
 * 6. French addresses use the localised slugs (`/fr/tarifs`, never `/fr/pricing`).
 */
import { canonicalWebPath, segmentOfPath } from "../locale";

export interface PageTags {
  /** The page's address (path, or absolute URL on one origin). */
  url: string;
  canonical?: string | null;
  /** hreflang code → address. */
  alternates: Record<string, string>;
  indexable: boolean;
}

const CODES: Record<string, "en" | "fr" | null> = {
  "en-CA": "en",
  "fr-CA": "fr",
  "x-default": null,
};

const pathOf = (url: string): string => {
  try {
    return new URL(url, "http://site.invalid").pathname.replace(/(.)\/+$/, "$1");
  } catch {
    return url;
  }
};

export function checkHreflang(pages: PageTags[]): string[] {
  const errors: string[] = [];
  const byPath = new Map(pages.map((p) => [pathOf(p.url), p]));
  for (const page of pages) {
    const self = pathOf(page.url);
    const own = segmentOfPath(self);
    const entries = Object.entries(page.alternates);
    if (canonicalWebPath(self) !== null) errors.push(`${self}: not the localised address`);
    if (page.indexable && page.canonical != null && pathOf(page.canonical) !== self) {
      errors.push(`${self}: canonical ${pathOf(page.canonical)} is not the page itself`);
    }
    if (!page.indexable || entries.length === 0) continue;
    for (const [code, target] of entries) {
      if (!(code in CODES)) {
        errors.push(`${self}: unknown hreflang "${code}"`);
        continue;
      }
      const lang = CODES[code];
      const path = pathOf(target);
      if (lang !== null && segmentOfPath(path) !== lang) {
        errors.push(`${self}: ${code} → ${path} is outside the /${lang} tree`);
      }
      if (canonicalWebPath(path) !== null) errors.push(`${self}: ${code} → ${path} not localised`);
      const other = byPath.get(path);
      if (other && !other.indexable) errors.push(`${self}: ${code} → ${path} is noindex`);
      if (lang !== null && other && own !== null && path !== self) {
        const back = Object.entries(other.alternates).find(
          ([c, t]) => CODES[c] === own && pathOf(t) === self,
        );
        if (!back) errors.push(`${self}: ${path} does not link back (not reciprocal)`);
      }
    }
    const ownCode = own === "fr" ? "fr-CA" : "en-CA";
    if (pathOf(page.alternates[ownCode] ?? "") !== self) {
      errors.push(`${self}: missing self-reference ${ownCode}`);
    }
    const xDefault = page.alternates["x-default"];
    if (!xDefault) errors.push(`${self}: missing x-default`);
    else {
      const english = page.alternates["en-CA"];
      const expected = english ?? page.alternates["fr-CA"];
      if (expected && pathOf(xDefault) !== pathOf(expected)) {
        errors.push(`${self}: x-default should be ${pathOf(expected)}`);
      }
    }
  }
  return errors;
}
