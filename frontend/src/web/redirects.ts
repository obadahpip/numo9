/**
 * Website redirects (Q-01-T20, the gap #2 pattern of src/routing/redirects.ts for the public
 * site). Pure function used by the middleware before the app's redirect map.
 *
 * - Locale aliases on any host: `/en-ca/…`, `/EN/…`, `/fr-CA/…` → 301 `/en/…`, `/fr/…`.
 * - Localised slugs on any host (X-03-T02): a page spelt in the other language's slugs →
 *   301 to its canonical address (`/fr/pricing` → `/fr/tarifs`, `/en/tarifs` → `/en/pricing`).
 * - On the website hosts (`NUMO9_WEB_HOSTS`, e.g. `numo9.ca,www.numo9.ca`): the root `/` → 307
 *   `/en` or `/fr` from the locale cookie / Accept-Language (it depends on the browser, so it is
 *   never cached), and legacy-style marketing paths (`/pricing`, `/plans`, `/accountants`,
 *   `/free-trial`, `/blog`, `/terms` …) → 307 into the locale tree (301 for French-only aliases
 *   such as `/tarifs`). On the app host these paths keep their app meaning (`/pricing` is the
 *   inventory price lists alias there).
 *
 * Locations are built only from the table below and the validated rest of the path — never from
 * the request's host — so this cannot be used as an open redirect.
 */
import { resolveLocale } from "@/i18n/locales";

import { canonicalWebPath, segmentForLocale, webPath, type WebSegment } from "./locale";

/**
 * Set on the request a localised-slug rewrite forwards (middleware step 6): the internal route it was
 * rewritten to. Next.js turns a rewrite into a proxied request — middleware runs again on the
 * internal route — whenever the rewrite URL's origin differs from the server's own (it normalises
 * `127.0.0.1` to `localhost`, so `next start --hostname 127.0.0.1` always proxies). Without this
 * marker that second pass saw `/fr/pricing`, redirected it to its canonical `/fr/tarifs`, and the
 * browser looped (`/fr/tarifs` → 301 `/fr/tarifs`). A client sending it gains nothing: it only
 * skips the website's canonical redirect for that exact path, and the page names its canonical
 * address anyway.
 */
export const REWRITTEN_HEADER = "x-numo9-rewritten";

export interface WebRedirect {
  location: string;
  status: 301 | 307;
}

export interface WebRedirectContext {
  host?: string | null;
  webHosts?: readonly string[];
  cookie?: string | null;
  acceptLanguage?: string | null;
}

/** Legacy / guessable marketing paths → path inside the locale tree (null segment = browser's). */
const LEGACY: ReadonlyMap<string, { path: string; segment: WebSegment | null }> = new Map([
  ["pricing", { path: "/pricing", segment: null }],
  ["prices", { path: "/pricing", segment: null }],
  ["plans", { path: "/pricing", segment: null }],
  ["packages", { path: "/pricing", segment: null }],
  ["features", { path: "/pricing", segment: null }],
  ["tarifs", { path: "/pricing", segment: "fr" }],
  ["forfaits", { path: "/pricing", segment: "fr" }],
  ["accountants", { path: "/accountants", segment: null }],
  ["for-accountants", { path: "/accountants", segment: null }],
  ["partners", { path: "/accountants", segment: null }],
  ["comptables", { path: "/accountants", segment: "fr" }],
  ["demo", { path: "/demo", segment: null }],
  ["trial", { path: "/start/trial", segment: null }],
  ["free-trial", { path: "/start/trial", segment: null }],
  ["start", { path: "/start/trial", segment: null }],
  ["essai", { path: "/start/trial", segment: "fr" }],
  ["products", { path: "/products", segment: null }],
  ["blog", { path: "/resources", segment: null }],
  ["resources", { path: "/resources", segment: null }],
  ["about", { path: "/about", segment: null }],
  ["contact", { path: "/contact", segment: null }],
  ["terms", { path: "/legal/terms", segment: null }],
  ["privacy", { path: "/legal/privacy", segment: null }],
  ["security", { path: "/legal/security", segment: null }],
  ["cookies", { path: "/legal/cookies", segment: null }],
]);

const SAFE_REST = /^(?:\/[a-z0-9-]+)*\/?$/;
const LOCALE_ALIAS = /^\/(en|fr)(?:[-_](ca))?(?=\/|$)/i;

/** `NUMO9_WEB_HOSTS="numo9.ca, www.numo9.ca"` → ["numo9.ca", "www.numo9.ca"]. */
export function webHosts(raw: string | undefined): string[] {
  return (raw ?? "")
    .split(",")
    .map((h) => h.trim().toLowerCase())
    .filter(Boolean);
}

function hostname(host: string | null | undefined): string {
  return (host ?? "").toLowerCase().replace(/:\d+$/, "");
}

export function resolveWebRedirect(
  pathname: string,
  context: WebRedirectContext = {},
): WebRedirect | null {
  // 1. Locale aliases (any host): /EN, /en-ca, /fr_CA → /en, /fr
  const alias = LOCALE_ALIAS.exec(pathname);
  if (alias && (alias[0] !== alias[0].toLowerCase() || alias[2])) {
    const rest = pathname.slice(alias[0].length);
    if (SAFE_REST.test(rest.toLowerCase())) {
      const location = `/${alias[1]!.toLowerCase()}${rest.toLowerCase()}`.replace(/\/$/, "") || "/";
      return { location: canonicalWebPath(location) ?? location, status: 301 };
    }
  }

  // 1b. Localised slugs (any host): /fr/pricing → /fr/tarifs, /en/produits → /en/products
  const canonical = canonicalWebPath(pathname);
  if (canonical !== null && SAFE_REST.test(pathname)) return { location: canonical, status: 301 };

  // 2. Website hosts only: the root and legacy marketing paths.
  if (!(context.webHosts ?? []).includes(hostname(context.host))) return null;
  const browserSegment = (): WebSegment =>
    segmentForLocale(
      resolveLocale({ cookie: context.cookie, acceptLanguage: context.acceptLanguage }),
    );
  if (pathname === "/") return { location: `/${browserSegment()}`, status: 307 };
  const path = pathname.toLowerCase().replace(/\/+$/, "");
  const [first = "", ...rest] = path.slice(1).split("/");
  const target = LEGACY.get(first);
  if (!target) return null;
  const tail = rest.length ? `/${rest.join("/")}` : "";
  if (!SAFE_REST.test(tail)) return null;
  // /products/payroll keeps its product; other paths ignore anything after the first segment.
  const suffix = first === "products" || first === "resources" || first === "blog" ? tail : "";
  const segment = target.segment ?? browserSegment();
  return {
    location: webPath(segment, `${target.path}${suffix}`),
    status: target.segment ? 301 : 307,
  };
}
