import { appleAppSiteAssociation, jsonResponse } from "@/mobile/appLinks";

/** `/.well-known/apple-app-site-association` (Y-01-T28): iOS Universal Links of the Numo9 app. */
export const dynamic = "force-dynamic";

export function GET(): Response {
  return jsonResponse(appleAppSiteAssociation());
}
