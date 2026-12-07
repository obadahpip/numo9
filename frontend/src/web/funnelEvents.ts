/**
 * The website's conversion funnel as cookie-less analytics events (Q-01-T26; goals Q-04-T09):
 *
 *   page  →  CTA  →  sign-up step  →  completed
 *
 * | Stage | Event | Props | Sent by |
 * |---|---|---|---|
 * | page | `pageview` | — | `<WebAnalytics>` on every route change |
 * | CTA | `cta_click` | `cta` (name), `target` (path) | `<WebAnalytics>`: any click on a `data-cta` element, or on a CMS block link to a funnel entry |
 * | sign-up step | `signup_step` | `path` (accountant / organisation), `step` | `SignupFunnel` on each step |
 * | completed | `signup_completed` | `path` | `SignupFunnel` when the sign-up is accepted |
 * | demo | `demo_started`, `demo_created` | — | `DemoLauncher` |
 * | lead | `lead_submitted` | `type` | lead forms (Q-02) |
 * | subscribe | `checkout_started` | `package`, `interval` | `/subscribe` before Stripe Checkout |
 *
 * **Goals** (Q-04-T09, set up in the analytics service): `trial_started` and `accountant_signup`
 * (sent with `signup_completed`), `demo_created`, and `subscription_started` — sent by the server
 * when Stripe confirms the subscription (`numo9.platform.analytics`), since the browser has left
 * for Checkout by then.
 *
 * No event carries a personal value: no name, email, organisation or query string (URLs are sent
 * without it, `analytics.ts`); nothing is stored on the visitor's device.
 */
export const FUNNEL_EVENTS = [
  "pageview",
  "cta_click",
  "signup_step",
  "signup_completed",
  "demo_started",
  "demo_created",
  "lead_submitted",
  "checkout_started",
  "trial_started",
  "accountant_signup",
] as const;

/** The analytics goals (Q-04-T09); `subscription_started` comes from the server. */
export const GOALS = [
  "trial_started",
  "accountant_signup",
  "demo_created",
  "subscription_started",
] as const;

export type FunnelEvent = (typeof FUNNEL_EVENTS)[number];

/** Paths that start a funnel: a link to one of them is a CTA even without `data-cta`. */
const FUNNEL_ENTRIES =
  /^\/(?:en|fr)\/(?:start\/(?:trial|accountant)|demo)(?:\/|$)|^\/subscribe(?:\/|$)/;

function pathOf(href: string): string {
  try {
    return new URL(href, window.location.origin).pathname;
  } catch {
    return "";
  }
}

/**
 * The CTA a click landed on, if any: the nearest `[data-cta]` element (named by it), or a link
 * inside a CMS block (`[data-block-type]`) that leads to a funnel entry (named `cms_<block type>`).
 */
export function ctaOf(target: EventTarget | null): { cta: string; target: string } | null {
  if (!(target instanceof Element)) return null;
  const named = target.closest<HTMLElement>("[data-cta]");
  if (named?.dataset.cta) {
    const href = named.getAttribute("href");
    return { cta: named.dataset.cta, target: href ? pathOf(href) : "" };
  }
  const link = target.closest<HTMLAnchorElement>("a[href]");
  const block = link?.closest<HTMLElement>("[data-block-type]");
  if (link && block) {
    const path = pathOf(link.getAttribute("href") ?? "");
    if (FUNNEL_ENTRIES.test(path)) return { cta: `cms_${block.dataset.blockType}`, target: path };
  }
  return null;
}
