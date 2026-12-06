/**
 * Server-side readers of the CMS public content API (Q-03-T07/T08/T09). Used by server
 * components and route handlers only (the backend address is not exposed to browsers).
 *
 * - Published content is fetched with Next.js ISR: `revalidate: 60` and a cache **tag** per page
 *   (`cmsTag`), so the revalidation webhook (Q-03-T09) refreshes a page as soon as it is
 *   published and, should the webhook be missed, it is never more than 60 s stale.
 * - Preview content (a signed token from the editor) is never cached.
 */
import type { CmsLocale, CmsPage, CmsPost, CmsPostList } from "./types";
import { CMS_LOCALES } from "./types";

export const CMS_REVALIDATE_SECONDS = 60;

/** Server-side fetches give up after this long (the website then shows its fallback copy). */
export const CMS_TIMEOUT_MS = 3000;

/** The backend for server-side reads — the same variable order as the website's catalogue loader. */
export function backendUrl(): string {
  return (
    process.env.NUMO9_PUBLIC_API_URL ??
    process.env.NUMO9_BACKEND_URL ??
    "http://localhost:8000"
  ).replace(/\/+$/, "");
}

export function isCmsLocale(value: string): value is CmsLocale {
  return (CMS_LOCALES as readonly string[]).includes(value.toLowerCase());
}

/** Cache tags: one per page address, one per language list, one for everything CMS. */
export const CMS_TAG_ALL = "cms";
export function cmsTag(locale: string, slug: string): string {
  return `cms:page:${locale.toLowerCase()}:${slug}`;
}
export function cmsListTag(locale: string): string {
  return `cms:pages:${locale.toLowerCase()}`;
}

export function cmsBlogTag(locale: string): string {
  return `cms:blog:${locale.toLowerCase()}`;
}
export function cmsPostTag(locale: string, slug: string): string {
  return `cms:post:${locale.toLowerCase()}:${slug}`;
}
export function cmsFaqTag(locale: string): string {
  return `cms:faq:${locale.toLowerCase()}`;
}

/** The website path of a CMS page (the generic route; Q-01 pages can map their own). */
export function cmsPath(locale: string, slug: string): string {
  return `/cms/${locale.toLowerCase()}/${encodeURIComponent(slug)}`;
}

export async function fetchPublishedPage(locale: string, slug: string): Promise<CmsPage | null> {
  const response = await fetch(
    `${backendUrl()}/api/public/v1/cms/pages/${locale.toLowerCase()}/${encodeURIComponent(slug)}/`,
    {
      headers: { Accept: "application/json" },
      signal: AbortSignal.timeout(CMS_TIMEOUT_MS),
      next: { revalidate: CMS_REVALIDATE_SECONDS, tags: [CMS_TAG_ALL, cmsTag(locale, slug)] },
    },
  );
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`CMS page ${locale}/${slug}: HTTP ${response.status}`);
  return (await response.json()) as CmsPage;
}

export async function fetchPreviewPage(token: string): Promise<CmsPage | null> {
  const response = await fetch(
    `${backendUrl()}/api/public/v1/cms/preview/?token=${encodeURIComponent(token)}`,
    { headers: { Accept: "application/json" }, cache: "no-store" },
  );
  if (!response.ok) return null;
  return (await response.json()) as CmsPage;
}

async function readJson<T>(url: string, tags: string[]): Promise<T | null> {
  const response = await fetch(url, {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(CMS_TIMEOUT_MS),
    next: { revalidate: CMS_REVALIDATE_SECONDS, tags: [CMS_TAG_ALL, ...tags] },
  });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`CMS ${url}: HTTP ${response.status}`);
  return (await response.json()) as T;
}

/** Published articles, newest first, 12 per page (Q-01-T19 Resources list). */
export async function fetchBlogList(
  locale: string,
  page = 1,
  topic?: string,
): Promise<CmsPostList | null> {
  const query = new URLSearchParams({ page: String(page) });
  if (topic) query.set("topic", topic);
  return readJson<CmsPostList>(
    `${backendUrl()}/api/public/v1/cms/blog/${locale.toLowerCase()}/?${query.toString()}`,
    [cmsBlogTag(locale)],
  );
}

/** One published article, or null (Q-01-T19 article template). */
export async function fetchBlogPost(locale: string, slug: string): Promise<CmsPost | null> {
  return readJson<CmsPost>(
    `${backendUrl()}/api/public/v1/cms/blog/${locale.toLowerCase()}/${encodeURIComponent(slug)}/`,
    [cmsPostTag(locale, slug)],
  );
}
