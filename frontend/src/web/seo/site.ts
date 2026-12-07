/**
 * Where the public website lives and whether search engines may index it (Q-04-T04/T05).
 *
 * - `NUMO9_SITE_URL` — the canonical origin of the website, `https://www.<domain>` in production
 *   (the apex redirects to it — infra/caddy/Caddyfile). Sitemap entries, canonical tags, hreflang
 *   and JSON-LD use it. Default `http://localhost:3000` (development).
 * - `NUMO9_SITE_ENV` — `production` is the only environment search engines may index; anything
 *   else (staging, preview, development, unset) is `noindex`: robots.txt disallows everything,
 *   every page says `noindex, nofollow` and the middleware adds `X-Robots-Tag` (staging also sits
 *   behind basic auth in Caddy).
 */
export type SiteEnv = "production" | "staging" | "development";

export function siteEnv(raw = process.env.NUMO9_SITE_ENV): SiteEnv {
  const value = raw?.trim().toLowerCase();
  return value === "production" || value === "staging" ? value : "development";
}

export function indexable(env: SiteEnv = siteEnv()): boolean {
  return env === "production";
}

export function siteUrl(raw = process.env.NUMO9_SITE_URL): string {
  const value = raw?.trim().replace(/\/+$/, "");
  if (value) {
    try {
      const url = new URL(value);
      if (url.protocol === "https:" || url.protocol === "http:") return url.origin;
    } catch {
      // fall through
    }
  }
  return "http://localhost:3000";
}

/** `absoluteUrl("/en/pricing")` → `https://www.numo9.ca/en/pricing`. */
export function absoluteUrl(path: string, origin = siteUrl()): string {
  return `${origin}${path.startsWith("/") ? path : `/${path}`}`;
}

/** Paths of the app (not the website) that robots.txt keeps crawlers out of in production. */
export const PRIVATE_PATHS = [
  "/api/",
  "/_allauth/",
  "/o/",
  "/p/",
  "/console",
  "/account",
  "/login",
  "/signup",
  "/verify",
  "/reset",
  "/invite",
  "/2fa",
  "/subscribe",
  "/pay/",
  "/q/",
  "/i/",
  "/cms/",
] as const;

/**
 * The `X-Robots-Tag` a page response gets (middleware), or null: everything outside production is
 * `noindex, nofollow`; in production the website (`/en`, `/fr`) and the developer portal are
 * indexable and every app page is `noindex`.
 */
export function robotsHeader(pathname: string, env: SiteEnv = siteEnv()): string | null {
  if (!indexable(env)) return "noindex, nofollow";
  if (/^\/(en|fr)(\/|$)/.test(pathname) || /^\/developers(\/|$)/.test(pathname)) return null;
  if (pathname === "/") return null; // redirects to /en
  return "noindex";
}

/**
 * Search-engine ownership tags (Q-04-T10), **production only**: `NUMO9_GOOGLE_SITE_VERIFICATION`
 * (`<meta name="google-site-verification">`) and `NUMO9_BING_SITE_VERIFICATION`
 * (`<meta name="msvalidate.01">`) — an alternative to the DNS records of the plan (TXT / CNAME),
 * which are preferred. Staging never carries them.
 */
export function verification(
  env: SiteEnv = siteEnv(),
  google = process.env.NUMO9_GOOGLE_SITE_VERIFICATION,
  bing = process.env.NUMO9_BING_SITE_VERIFICATION,
): { google?: string; other?: Record<string, string> } | undefined {
  if (!indexable(env)) return undefined;
  const g = google?.trim();
  const b = bing?.trim();
  if (!g && !b) return undefined;
  return { ...(g ? { google: g } : {}), ...(b ? { other: { "msvalidate.01": b } } : {}) };
}
