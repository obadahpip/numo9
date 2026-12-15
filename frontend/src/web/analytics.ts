/**
 * Cookie-less website analytics (Q-01-T08 hook; goals in Q-01-T26 / Q-04-T09). Events go to a
 * Plausible-compatible endpoint (`POST {endpoint}` with `{name, url, domain, referrer, props}`) via
 * `navigator.sendBeacon`: no cookie, no localStorage, no identifier is created on the visitor's
 * device, so no consent banner is needed for analytics. Nothing is sent when no endpoint is
 * configured (`NUMO9_ANALYTICS_URL`, passed to `<WebAnalytics>` by the website layout), when the
 * visitor asks not to be tracked (Do Not Track / Global Privacy Control), or on the server.
 * Query strings are dropped from URLs (they can carry e-mail addresses or tokens).
 *
 * **Language dimension** (X-03-T15): every event carries the custom property `locale` — `en-CA`
 * or `fr-CA`, the language of the page that sent it (`<html lang>`, set by the website and the app
 * layouts) — and the server's goal carries the organisation's (`numo9.platform.analytics`), so the
 * dashboard and the funnels split EN and FR (docs/architecture/website-analytics.md § Language).
 */
export interface AnalyticsConfig {
  endpoint: string;
  domain: string;
}

export type AnalyticsProps = Record<string, string | number | boolean>;

let config: AnalyticsConfig | null = null;

export function configureAnalytics(next: AnalyticsConfig | null): void {
  config = next;
}

/** `https://www.x/en/pricing?email=a@b#top` → `https://www.x/en/pricing`. */
export function cleanUrl(href: string): string {
  try {
    const url = new URL(href);
    return `${url.origin}${url.pathname}`;
  } catch {
    return "";
  }
}

function optedOut(): boolean {
  const nav = navigator as Navigator & { globalPrivacyControl?: boolean };
  return nav.doNotTrack === "1" || nav.globalPrivacyControl === true;
}

/** The page's language as the analytics dimension: `fr…` → `fr-CA`, anything else `en-CA`. */
export function pageLocale(lang = document.documentElement.lang): "en-CA" | "fr-CA" {
  return lang.trim().toLowerCase().startsWith("fr") ? "fr-CA" : "en-CA";
}

/** Send one event (`pageview`, `cta_click`, `signup_step` …); returns true when it was sent. */
export function trackEvent(name: string, props?: AnalyticsProps): boolean {
  if (typeof window === "undefined" || config === null || optedOut()) return false;
  const body = JSON.stringify({
    name,
    url: cleanUrl(window.location.href),
    domain: config.domain,
    referrer: document.referrer ? cleanUrl(document.referrer) : null,
    props: { ...props, locale: pageLocale() },
  });
  if (typeof navigator.sendBeacon === "function") {
    return navigator.sendBeacon(config.endpoint, new Blob([body], { type: "text/plain" }));
  }
  void fetch(config.endpoint, {
    method: "POST",
    body,
    keepalive: true,
    credentials: "omit",
    headers: { "Content-Type": "text/plain" },
  }).catch(() => undefined);
  return true;
}
