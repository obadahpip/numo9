/**
 * In-app Help search (T-04-T14): a small ranked search over the guides index
 * (`guides-index.json`, generated from `docs/guides` and `docs/user-guide` by
 * `tools/docs/build_help_index.py`). Runs in the browser — no request leaves the page.
 *
 * Every query word must appear (accents and case ignored, word starts match: "lock" finds
 * "locks", "Lock dates"); a section heading match counts most, then the page title, then the text.
 */

export interface GuideSection {
  page: string;
  section: string;
  url: string;
  text: string;
}

export interface HelpHit extends GuideSection {
  score: number;
}

export function fold(text: string): string {
  return text.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase();
}

function words(text: string): string[] {
  return fold(text)
    .split(/[^a-z0-9]+/)
    .filter(Boolean);
}

function matches(haystack: string[], word: string): boolean {
  return haystack.some((candidate) => candidate.startsWith(word));
}

export function searchGuides(index: readonly GuideSection[], query: string, limit = 12): HelpHit[] {
  const terms = words(query);
  if (terms.length === 0) return [];
  const hits: HelpHit[] = [];
  for (const entry of index) {
    const section = words(entry.section);
    const page = words(entry.page);
    const text = words(entry.text);
    let score = 0;
    let all = true;
    for (const term of terms) {
      const inSection = matches(section, term);
      const inPage = matches(page, term);
      const inText = matches(text, term);
      if (!inSection && !inPage && !inText) {
        all = false;
        break;
      }
      score += (inSection ? 6 : 0) + (inPage ? 3 : 0) + (inText ? 1 : 0);
    }
    if (!all) continue;
    if (fold(entry.section).includes(fold(query.trim()))) score += 5;
    if (entry.url.startsWith("guides/")) score += 1; // task guides first on a tie
    hits.push({ ...entry, score });
  }
  return hits.sort((a, b) => b.score - a.score || a.url.localeCompare(b.url)).slice(0, limit);
}

/** Absolute URL of a guide section on the documentation site. */
export function docsUrl(path: string, base = docsBase()): string {
  return base.replace(/\/+$/, "") + "/" + path.replace(/^\/+/, "");
}

/** Where the documentation site is served: `NEXT_PUBLIC_DOCS_URL`, else `/docs` on this host. */
export function docsBase(): string {
  return process.env.NEXT_PUBLIC_DOCS_URL || "/docs";
}
