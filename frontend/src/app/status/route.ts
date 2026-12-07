import { NextResponse, type NextRequest } from "next/server";

import { statusUrl } from "@/web/layout/SiteFooter";

/**
 * `/status` (Q-04-T12, [EXTRA] E12): the app's "System status" link (account menu) — redirects to
 * the status page (`NUMO9_STATUS_URL`, e.g. `https://status.<domain>`, Uptime Kuma). Read on the
 * server, so the app needs no public build variable; without a configured status page it opens
 * the website's contact page instead of a dead end.
 */
export function GET(request: NextRequest): NextResponse {
  const target = statusUrl() ?? new URL("/en/contact", request.nextUrl.origin).toString();
  return NextResponse.redirect(target, 302);
}
