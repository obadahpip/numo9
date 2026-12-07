import { beforeEach, describe, expect, it, vi } from "vitest";

import { GET as exitPreview } from "@/app/api/cms/preview/exit/route";
import { GET as openPreview } from "@/app/api/cms/preview/route";

import { cmsPageFixture } from "./fixtures";
import { loadCmsPage } from "./load";
import { CMS_PREVIEW_COOKIE, safeReturnPath } from "./preview";

/**
 * Q-03-T08: the editor's signed token → draft mode → the latest revision; without draft mode and
 * the token, only published content is ever read.
 */
const headers = vi.hoisted(() => {
  const jar = new Map<string, string>();
  const state = { enabled: false };
  return {
    jar,
    state,
    draftMode: vi.fn(async () => ({
      get isEnabled() {
        return state.enabled;
      },
      enable: vi.fn(() => {
        state.enabled = true;
      }),
      disable: vi.fn(() => {
        state.enabled = false;
      }),
    })),
    cookies: vi.fn(async () => ({
      get: (name: string) => (jar.has(name) ? { name, value: jar.get(name)! } : undefined),
      set: vi.fn((name: string, value: string, options: Record<string, unknown>) => {
        jar.set(name, value);
        (jar as unknown as { options?: unknown }).options = options;
      }),
      delete: vi.fn((name: string) => jar.delete(name)),
    })),
  };
});
vi.mock("next/headers", () => ({ draftMode: headers.draftMode, cookies: headers.cookies }));

const calls: string[] = [];
function backend(previewOk: boolean) {
  return vi.fn(async (url: string) => {
    calls.push(url);
    if (url.includes("/cms/preview/")) {
      return previewOk
        ? Response.json(cmsPageFixture({ title: "Pricing (draft)", version: 2, preview: true }))
        : Response.json({ code: "cms.preview.expired" }, { status: 404 });
    }
    return Response.json(cmsPageFixture());
  });
}

beforeEach(() => {
  headers.jar.clear();
  headers.state.enabled = false;
  calls.length = 0;
});

describe("preview route", () => {
  it("a valid token turns on draft mode, keeps the token in an http-only cookie, opens the page", async () => {
    vi.stubGlobal("fetch", backend(true));
    const response = await openPreview(
      new Request("https://www.numo9.test/api/cms/preview?token=signed%3Atoken"),
    );
    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toBe("https://www.numo9.test/cms/en-ca/pricing");
    expect(headers.state.enabled).toBe(true);
    expect(headers.jar.get(CMS_PREVIEW_COOKIE)).toBe("signed:token");
    expect((headers.jar as unknown as { options: Record<string, unknown> }).options).toMatchObject({
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: 3600,
    });
    expect(calls[0]).toContain("/api/public/v1/cms/preview/?token=signed%3Atoken");
  });

  it("a CMS page the website shows opens at its website address (Q-01-T10)", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () =>
        Response.json(
          cmsPageFixture({ key: "products-payroll", slug: "products-payroll", preview: true }),
        ),
      ),
    );
    const response = await openPreview(
      new Request("https://www.numo9.test/api/cms/preview?token=t"),
    );
    expect(response.headers.get("location")).toBe("https://www.numo9.test/en/products/payroll");
  });

  it("an invalid or missing token changes nothing", async () => {
    vi.stubGlobal("fetch", backend(false));
    const bad = await openPreview(new Request("https://www.numo9.test/api/cms/preview?token=x"));
    expect(bad.status).toBe(404);
    const none = await openPreview(new Request("https://www.numo9.test/api/cms/preview"));
    expect(none.status).toBe(404);
    expect(headers.state.enabled).toBe(false);
    expect(headers.jar.size).toBe(0);
  });

  it("exit turns draft mode off and only returns to site paths", async () => {
    headers.state.enabled = true;
    headers.jar.set(CMS_PREVIEW_COOKIE, "t");
    const response = await exitPreview(
      new Request("https://www.numo9.test/api/cms/preview/exit?path=%2Fcms%2Fen-ca%2Fpricing"),
    );
    expect(response.headers.get("location")).toBe("https://www.numo9.test/cms/en-ca/pricing");
    expect(headers.state.enabled).toBe(false);
    expect(headers.jar.has(CMS_PREVIEW_COOKIE)).toBe(false);
    expect(safeReturnPath("//evil.example")).toBe("/");
    expect(safeReturnPath("https://evil.example")).toBe("/");
    expect(safeReturnPath(null)).toBe("/");
  });
});

describe("loadCmsPage", () => {
  it("the public reads published content only, even with a stray cookie", async () => {
    vi.stubGlobal("fetch", backend(true));
    headers.jar.set(CMS_PREVIEW_COOKIE, "t");
    const page = await loadCmsPage("en-ca", "pricing");
    expect(page?.title).toBe("Pricing");
    expect(calls).toEqual(["http://localhost:8000/api/public/v1/cms/pages/en-ca/pricing/"]);
  });

  it("the editor in draft mode sees the latest revision of that page", async () => {
    vi.stubGlobal("fetch", backend(true));
    headers.state.enabled = true;
    headers.jar.set(CMS_PREVIEW_COOKIE, "t");
    expect((await loadCmsPage("en-ca", "pricing"))?.title).toBe("Pricing (draft)");
    // the token is for another page: that page's published content, not the draft
    expect((await loadCmsPage("en-ca", "about"))?.title).toBe("Pricing");
    expect(await loadCmsPage("de-de", "pricing")).toBeNull();
  });

  it("published pages are fetched with ISR (60 s) and the page's cache tag", async () => {
    const fetchMock = backend(true);
    vi.stubGlobal("fetch", fetchMock);
    await loadCmsPage("en-ca", "pricing");
    expect(fetchMock.mock.calls[0]).toBeDefined();
    const init = (
      fetchMock.mock.calls[0] as unknown as [string, RequestInit & { next: unknown }]
    )[1];
    expect(init.next).toEqual({ revalidate: 60, tags: ["cms", "cms:page:en-ca:pricing"] });
  });
});
