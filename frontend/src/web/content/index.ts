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
 * - `page(segment, slug)` — a published CMS page (or the editor's draft in preview mode) for the
 *   page's language, or null when there is none or the CMS can't be reached (the page then shows
 *   its catalogue fallback). Product pages (Q-01-T10), About, Contact and Legal (Q-01-T19).
 * - `posts(segment, page)` / `post(segment, slug)` — published blog articles (Resources, Q-01-T19):
 *   a page of the list (null when the CMS can't be reached) and one article (null = 404).
 *
 * The CMS source (`./cms.ts`) is registered by `./register.ts`, imported by every website page
 * that reads content.
 */
import type { CmsPage, CmsPost, CmsPostList } from "@/website/cms/types";

import type { WebSegment } from "../locale";

export type { CmsPage, CmsPost, CmsPostList };

export interface Testimonial {
  quote: string;
  name: string;
  role: string;
  organisation: string;
}

export interface ContentSource {
  testimonials(segment: WebSegment): Promise<Testimonial[]>;
  page(segment: WebSegment, slug: string): Promise<CmsPage | null>;
  posts(segment: WebSegment, page: number): Promise<CmsPostList | null>;
  post(segment: WebSegment, slug: string): Promise<CmsPost | null>;
}

/** Message-catalogue copy only: no testimonials, no CMS pages. */
export const staticContent: ContentSource = {
  testimonials: async () => [],
  page: async () => null,
  posts: async () => null,
  post: async () => null,
};

let source: ContentSource = staticContent;

export function registerContentSource(next: ContentSource): void {
  source = next;
}

export function contentSource(): ContentSource {
  return source;
}
