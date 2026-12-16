/**
 * Y-01-T28: the files that let the Numo9 app open this host's links (iOS Universal Links, Android
 * App Links with `autoVerify`), served by the frontend on the app host:
 *
 * - `/.well-known/apple-app-site-association` — `applinks` for `<TEAM_ID>.<bundle id>`:
 *   `NUMO9_APPLE_TEAM_ID` (10 characters, from the client's Apple Developer account) and
 *   `NUMO9_IOS_BUNDLE_IDS` (comma-separated; default `ca.numo9.app`);
 * - `/.well-known/assetlinks.json` — `NUMO9_ANDROID_PACKAGES` (default `ca.numo9.app`) and
 *   `NUMO9_ANDROID_CERT_SHA256` (comma-separated SHA-256 fingerprints of the Play App Signing key
 *   and the upload key, `AB:CD:…`).
 *
 * The paths are the app's: record links `/org/<org>/<kind>/<id>` and the web app's record pages
 * that the app also opens (`/o/<org>/purchases/bills/<id>`…, mobile/src/links/parse.ts). Without a
 * team id / fingerprint the files list no app (the OS then keeps the links in the browser).
 */

export const APP_LINK_PATHS = [
  "/org/*",
  "/o/*/purchases/bills/*",
  "/o/*/purchases/expense-claims/*",
  "/o/*/purchases/capture/*",
  "/o/*/tax/payments/*",
  "/o/*/sales/invoices/*",
] as const;

function list(raw: string | undefined, fallback: string[] = []): string[] {
  const values = (raw ?? "")
    .split(",")
    .map((v) => v.trim())
    .filter(Boolean);
  return values.length > 0 ? values : fallback;
}

const TEAM_ID = /^[A-Z0-9]{10}$/;
const BUNDLE_ID = /^[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/;
const FINGERPRINT = /^([0-9A-F]{2}:){31}[0-9A-F]{2}$/;

export interface AppLinkEnv {
  teamId?: string;
  iosBundleIds?: string;
  androidPackages?: string;
  androidFingerprints?: string;
}

function env(): AppLinkEnv {
  return {
    teamId: process.env.NUMO9_APPLE_TEAM_ID,
    iosBundleIds: process.env.NUMO9_IOS_BUNDLE_IDS,
    androidPackages: process.env.NUMO9_ANDROID_PACKAGES,
    androidFingerprints: process.env.NUMO9_ANDROID_CERT_SHA256,
  };
}

export function appleAppSiteAssociation(config: AppLinkEnv = env()) {
  const teamId = config.teamId?.trim() ?? "";
  const bundles = list(config.iosBundleIds, ["ca.numo9.app"]).filter((b) => BUNDLE_ID.test(b));
  const appIDs = TEAM_ID.test(teamId) ? bundles.map((bundle) => `${teamId}.${bundle}`) : [];
  return {
    applinks: {
      details:
        appIDs.length > 0
          ? [{ appIDs, components: APP_LINK_PATHS.map((path) => ({ "/": path })) }]
          : [],
    },
  };
}

export function assetLinks(config: AppLinkEnv = env()) {
  const fingerprints = list(config.androidFingerprints)
    .map((f) => f.toUpperCase())
    .filter((f) => FINGERPRINT.test(f));
  if (fingerprints.length === 0) return [];
  return list(config.androidPackages, ["ca.numo9.app"])
    .filter((p) => BUNDLE_ID.test(p))
    .map((package_name) => ({
      relation: ["delegate_permission/common.handle_all_urls"],
      target: { namespace: "android_app", package_name, sha256_cert_fingerprints: fingerprints },
    }));
}

/** JSON without redirects or a file extension (Apple fetches the AASA path as is). */
export function jsonResponse(body: unknown): Response {
  return new Response(JSON.stringify(body), {
    headers: {
      "Content-Type": "application/json",
      "Cache-Control": "public, max-age=3600",
    },
  });
}
