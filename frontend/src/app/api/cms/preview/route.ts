import { cookies, draftMode } from "next/headers";
import { NextResponse } from "next/server";

import { webPathOfCmsPage } from "@/web/content/pages";
import { cmsPath, fetchPreviewPage } from "@/website/cms/api";
import { CMS_PREVIEW_COOKIE, CMS_PREVIEW_MAX_AGE } from "@/website/cms/preview";

/**
 * `GET /api/cms/preview?token=…` (Q-03-T08): the editor's Preview link. The token is checked by
 * the backend (signed, one hour); a valid one turns on Next.js draft mode, keeps the token in an
 * http-only cookie and opens the page — at its website address when the website shows that CMS
 * page (`products-payroll` → `/en/products/payroll`, Q-01-T10), else the generic `/cms/…` route;
 * an invalid or expired one changes nothing (404).
 */
export async function GET(request: Request): Promise<Response> {
  const token = new URL(request.url).searchParams.get("token") ?? "";
  const page = token ? await fetchPreviewPage(token) : null;
  if (page === null) {
    return new NextResponse(
      "This preview link has expired. Open the preview again from the editor.",
      {
        status: 404,
        headers: { "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store" },
      },
    );
  }
  (await draftMode()).enable();
  (await cookies()).set(CMS_PREVIEW_COOKIE, token, {
    httpOnly: true,
    secure: process.env.NODE_ENV === "production",
    sameSite: "lax",
    path: "/",
    maxAge: CMS_PREVIEW_MAX_AGE,
  });
  const target = webPathOfCmsPage(page.locale, page.slug) ?? cmsPath(page.locale, page.slug);
  const response = NextResponse.redirect(new URL(target, request.url));
  response.headers.set("Cache-Control", "no-store");
  return response;
}
