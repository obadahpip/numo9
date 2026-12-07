import { cookies, draftMode } from "next/headers";
import { NextResponse } from "next/server";

import { CMS_PREVIEW_COOKIE, safeReturnPath } from "@/website/cms/preview";

/** `GET /api/cms/preview/exit?path=/…` (Q-03-T08): leave preview, back to the published page. */
export async function GET(request: Request): Promise<Response> {
  (await draftMode()).disable();
  (await cookies()).delete(CMS_PREVIEW_COOKIE);
  const path = safeReturnPath(new URL(request.url).searchParams.get("path"));
  return NextResponse.redirect(new URL(path, request.url));
}
