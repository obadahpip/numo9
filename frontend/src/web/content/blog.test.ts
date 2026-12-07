import { afterEach, describe, expect, it, vi } from "vitest";

import { fetchBlogList, fetchBlogPost } from "@/website/cms/api";
import type { CmsPost } from "@/website/cms/types";

import { createCmsContent } from "./cms";
import { longDate } from "../resources/date";
import { contactEmail } from "../company/ContactFormSlot";

/** Q-01-T19 — Resources (blog) reads, article bodies in the website's language tree. */
const post: CmsPost = {
  slug: "gst-hst-filing-frequency",
  title: "GST/HST filing frequency",
  excerpt: "How the CRA sets your reporting period.",
  author_name: "Numo9 team",
  topic: "sales-tax",
  published_at: "2026-12-01T14:00:00+00:00",
  cover: null,
  locale: "en-ca",
  body: '<p>See <a href="/pricing">packages</a> and <a href="https://www.canada.ca">CRA</a>.</p>',
  meta_description: "How the CRA sets your reporting period.",
  alternates: [],
};

afterEach(() => vi.unstubAllGlobals());

describe("blog readers", () => {
  it("list: page and topic in the query, ISR 60 s with the blog tag; 404 → null", async () => {
    const fetchMock = vi.fn(async (url: string) =>
      url.includes("/fr-ca/")
        ? new Response("{}", { status: 404 })
        : Response.json({ count: 1, page: 2, pages: 2, results: [post] }),
    );
    vi.stubGlobal("fetch", fetchMock);
    const list = await fetchBlogList("en-ca", 2, "sales-tax");
    expect(list?.results[0]?.slug).toBe(post.slug);
    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit & { next: unknown },
    ];
    expect(url).toBe("http://localhost:8000/api/public/v1/cms/blog/en-ca/?page=2&topic=sales-tax");
    expect(init.next).toEqual({ revalidate: 60, tags: ["cms", "cms:blog:en-ca"] });
    expect(init.signal).toBeInstanceOf(AbortSignal);
    expect(await fetchBlogList("fr-ca")).toBeNull();
  });

  it("article: its own tag; a server error throws (the source turns it into null)", async () => {
    const fetchMock = vi.fn(async () => Response.json(post));
    vi.stubGlobal("fetch", fetchMock);
    expect((await fetchBlogPost("en-ca", post.slug))?.title).toBe(post.title);
    const init = (fetchMock.mock.calls[0] as unknown as [string, { next: unknown }])[1];
    expect(init.next).toEqual({
      revalidate: 60,
      tags: ["cms", `cms:post:en-ca:${post.slug}`],
    });
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("oops", { status: 500 })),
    );
    await expect(fetchBlogPost("en-ca", "x")).rejects.toThrow("HTTP 500");
  });
});

describe("blog through the content source", () => {
  it("reads in the page's language; article links go to the website's language tree", async () => {
    const posts = vi.fn(async () => ({ count: 1, page: 1, pages: 1, results: [post] }));
    const read = vi.fn(async () => post);
    const source = createCmsContent({ posts, post: read });
    expect((await source.posts("fr", 1))?.count).toBe(1);
    expect(posts).toHaveBeenCalledWith("fr-ca", 1);
    const article = await source.post("fr", post.slug);
    expect(read).toHaveBeenCalledWith("fr-ca", post.slug);
    expect(article?.body).toContain('href="/fr/pricing"');
    expect(article?.body).toContain('href="https://www.canada.ca"');
  });
});

describe("helpers", () => {
  it("long dates in Toronto time, in the page's language", () => {
    expect(longDate("2026-12-01T14:00:00+00:00", "en-CA")).toBe("December 1, 2026");
    expect(longDate("2026-12-01T14:00:00+00:00", "fr-CA")).toBe("1 décembre 2026");
    expect(longDate("not a date", "en-CA")).toBe("");
  });

  it("contact address only when it is a plain email address", () => {
    expect(contactEmail("hello@numo9.ca")).toBe("hello@numo9.ca");
    expect(contactEmail(" hello@numo9.ca ")).toBe("hello@numo9.ca");
    expect(contactEmail(undefined)).toBeNull();
    expect(contactEmail("")).toBeNull();
    expect(contactEmail('x@y.ca"><script>')).toBeNull();
    expect(contactEmail("javascript:alert(1)")).toBeNull();
  });
});
