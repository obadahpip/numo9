import { NextResponse, type NextRequest } from "next/server";

/**
 * `/pay/<token>/r/<revision>` (P-02-T13): a pay link that names the revision it was sent for
 * (e.g. an email sent for 101). The page always pays the current revision, so this answers a 302
 * to `/pay/<token>` — the page shows "This invoice was updated to 101-1 on <date>" from the API's
 * `superseded` data when the named revision isn't current.
 */
export function GET(
  request: NextRequest,
  context: { params: Promise<{ token: string; revision: string }> },
): Promise<NextResponse> {
  return context.params.then(({ token }) => {
    const target = new URL(`/pay/${encodeURIComponent(token)}`, request.url);
    return NextResponse.redirect(target, 302);
  });
}
