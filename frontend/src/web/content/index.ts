/**
 * Content seam of the public website (Q-01): where page copy that the Platform Owner edits comes
 * from. Today every page renders its copy from the message catalogues (`web.*` keys, both
 * languages); the CMS (Q-03, backend app `website_cms`, public API
 * `/api/public/v1/cms/pages/<locale>/<slug>/`) plugs in here with `registerContentSource()` — pages
 * need no change: a source answers `null` / `[]` for what it doesn't have and the page keeps its
 * catalogue copy.
 *
 * - `testimonials(segment)` — **genuine, client-supplied** quotes only. The static source has none,
 *   so the home page's social-proof section is not rendered at all (no invented quotes).
 * - `page(segment, slug)` — CMS blocks for a page (product pages, legal pages, articles: Q-01-T10 /
 *   T19), or null.
 */
import type { WebSegment } from "../locale";

export interface Testimonial {
  quote: string;
  name: string;
  role: string;
  organisation: string;
}

/** A CMS page as Q-03 serves it (typed blocks); the renderer arrives with Q-01-T10. */
export interface CmsPage {
  slug: string;
  title: string;
  blocks: { type: string; [field: string]: unknown }[];
}

export interface ContentSource {
  testimonials(segment: WebSegment): Promise<Testimonial[]>;
  page(segment: WebSegment, slug: string): Promise<CmsPage | null>;
}

/** Message-catalogue copy only: no testimonials, no CMS pages. */
export const staticContent: ContentSource = {
  testimonials: async () => [],
  page: async () => null,
};

let source: ContentSource = staticContent;

export function registerContentSource(next: ContentSource): void {
  source = next;
}

export function contentSource(): ContentSource {
  return source;
}
