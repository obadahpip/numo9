/**
 * The CMS content source of the website (Q-01 ← Q-03): pages come from the public content API
 * through `loadCmsPage` (ISR 60 s + on-publish revalidation tags, the editor's draft in preview
 * mode), in the page's language, with their links rewritten into the website's language tree.
 * A CMS that can't be reached never breaks a page: the source answers null and the page shows its
 * message-catalogue fallback.
 */
import { fetchBlogList, fetchBlogPost } from "@/website/cms/api";
import { loadCmsPage } from "@/website/cms/load";

import type { WebSegment } from "../locale";

import type { ContentSource } from "./index";
import { localizeHtml, localizePage } from "./links";
import { cmsLocaleOf } from "./pages";

export interface CmsReaders {
  page: typeof loadCmsPage;
  posts: typeof fetchBlogList;
  post: typeof fetchBlogPost;
}

const READERS: CmsReaders = { page: loadCmsPage, posts: fetchBlogList, post: fetchBlogPost };

async function orNull<T>(read: () => Promise<T | null>): Promise<T | null> {
  try {
    return await read();
  } catch {
    return null;
  }
}

export function createCmsContent(readers: Partial<CmsReaders> = {}): ContentSource {
  const read = { ...READERS, ...readers };
  return {
    // Testimonials are not a CMS block type yet: genuine quotes only, none until supplied.
    testimonials: async () => [],
    page: async (segment: WebSegment, slug: string) => {
      const page = await orNull(() => read.page(cmsLocaleOf(segment), slug));
      return page ? localizePage(page, segment) : null;
    },
    posts: (segment: WebSegment, page: number) =>
      orNull(() => read.posts(cmsLocaleOf(segment), page)),
    post: async (segment: WebSegment, slug: string) => {
      const post = await orNull(() => read.post(cmsLocaleOf(segment), slug));
      return post ? { ...post, body: localizeHtml(post.body, segment) } : null;
    },
  };
}

export const cmsContent: ContentSource = createCmsContent();
