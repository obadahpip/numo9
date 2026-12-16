import { assetLinks, jsonResponse } from "@/mobile/appLinks";

/** `/.well-known/assetlinks.json` (Y-01-T28): Android App Links of the Numo9 app. */
export const dynamic = "force-dynamic";

export function GET(): Response {
  return jsonResponse(assetLinks());
}
