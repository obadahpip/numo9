import { NextResponse, type NextRequest } from "next/server";

import { resolveRedirect } from "@/routing/redirects";
import { CURRENT_ORG_COOKIE } from "@/routing/routes";
import {
  analyticsOrigin,
  buildCsp,
  captchaProvider,
  connectSources,
  cspHeaderName,
  cspMode,
  generateNonce,
} from "@/security/csp";
import { LOCALE_COOKIE, pseudoLocaleEnabled } from "@/i18n/locales";
import { PATH_HEADER } from "@/i18n/routeMessages";
import {
  pathWithoutLocale,
  segmentOfPath,
  WEB_LOCALE_HEADER,
  webLocaleForPath,
} from "@/web/locale";
import { robotsHeader } from "@/web/seo/site";
import { resolveWebRedirect, REWRITTEN_HEADER, webHosts } from "@/web/redirects";

/**
 * Every page request:
 * 1. redirect maps: the website's (Q-01-T20: locale aliases, and on the website hosts of
 *    NUMO9_WEB_HOSTS the root and legacy marketing paths), then the app's (S-01-T14): root,
 *    `/o/:org` and legacy-style URLs land on the right module;
 * 2. Content Security Policy with a fresh nonce (S-03-T02). The nonce goes to Next.js in the
 *    request's CSP header (it adds it to its inline scripts) and to the browser in the response;
 * 3. public website pages (`/en/…`, `/fr/…`, Q-01-T05): the locale of the URL prefix in the
 *    `x-numo9-locale` request header, read by the next-intl request config;
 * 4. `X-Robots-Tag` (Q-04-T04): `noindex, nofollow` everywhere outside production; in production
 *    only the website and the developer portal are indexable.
 * 5. the page's path in `x-numo9-path` (X-01-T10): the root layout sends the browser only that
 *    route segment's messages.
 * 6. localised French slugs (X-03-T02): `/fr/tarifs` is rewritten to its route `/fr/pricing`
 *    (the address bar keeps `/fr/tarifs`); the English spelling was redirected in step 1.
 */
export function middleware(request: NextRequest): NextResponse {
  const pathname = request.nextUrl.pathname;
  const ourRewrite = request.headers.get(REWRITTEN_HEADER) === pathname;
  const redirect =
    (ourRewrite
      ? null
      : resolveWebRedirect(pathname, {
          host: request.headers.get("host") ?? request.nextUrl.host,
          webHosts: webHosts(process.env.NUMO9_WEB_HOSTS),
          cookie: request.cookies.get(LOCALE_COOKIE)?.value,
          acceptLanguage: request.headers.get("accept-language"),
        })) ??
    resolveRedirect(request.nextUrl.pathname, {
      currentOrg: request.cookies.get(CURRENT_ORG_COOKIE)?.value,
    });
  if (redirect !== null) {
    const url = request.nextUrl.clone(); // keeps the query string
    url.pathname = redirect.location;
    return NextResponse.redirect(url, redirect.status);
  }

  const nonce = generateNonce();
  const policy = buildCsp({
    nonce,
    dev: process.env.NODE_ENV === "development",
    // The cookie-less analytics endpoint (Q-04-T09) is called from every website page.
    connectSrc: [
      ...connectSources(process.env.NUMO9_CSP_CONNECT_SRC),
      ...analyticsOrigin(process.env.NUMO9_ANALYTICS_URL),
    ],
    storageSrc: connectSources(process.env.NUMO9_CSP_STORAGE_SRC),
    captcha: process.env.NUMO9_CAPTCHA_SITE_KEY
      ? captchaProvider(process.env.NUMO9_CAPTCHA_PROVIDER)
      : null,
  });
  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", policy);
  requestHeaders.delete(WEB_LOCALE_HEADER); // never trust a client-sent value
  requestHeaders.delete(REWRITTEN_HEADER);
  // A localised French address is served by its internal (English-named) route (X-03-T02).
  const segment = segmentOfPath(request.nextUrl.pathname);
  const route =
    segment === null
      ? request.nextUrl.pathname
      : `/${segment}${pathWithoutLocale(request.nextUrl.pathname)}`.replace(/\/$/, "");
  // The page's path, for its per-route client catalogue (X-01-T10).
  requestHeaders.set(PATH_HEADER, route);
  const webLocale = webLocaleForPath(request.nextUrl.pathname, {
    cookie: request.cookies.get(LOCALE_COOKIE)?.value,
    pseudo: pseudoLocaleEnabled(),
  });
  if (webLocale !== null) requestHeaders.set(WEB_LOCALE_HEADER, webLocale);

  let response: NextResponse;
  if (segment !== null && route !== request.nextUrl.pathname.replace(/\/$/, "")) {
    const target = request.nextUrl.clone(); // keeps the query string
    target.pathname = route;
    requestHeaders.set(REWRITTEN_HEADER, route);
    response = NextResponse.rewrite(target, { request: { headers: requestHeaders } });
  } else {
    response = NextResponse.next({ request: { headers: requestHeaders } });
  }
  response.headers.set(cspHeaderName(cspMode(process.env.NUMO9_CSP_MODE)), policy);
  const robots = robotsHeader(request.nextUrl.pathname);
  if (robots) response.headers.set("X-Robots-Tag", robots);
  return response;
}

export const config = {
  // Pages only: skip Next.js internals, API routes and well-known static files.
  matcher: ["/((?!_next/|api/|favicon\\.ico$|robots\\.txt$|sitemap\\.xml$|sitemaps/).*)"],
};
