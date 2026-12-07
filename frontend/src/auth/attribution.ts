/**
 * Acquisition attribution sent with the sign-up (U-08-T07) and the website's lead forms
 * (Q-02-T06): the UTM parameters, referral source and promo code of the link the visitor arrived
 * by (`?utm_source=…&ref=…&promo=…`), the page that referred them and the page they landed on.
 *
 * **First touch, cookie-less.** The website remembers the source of the *first* page of the visit
 * in the tab's `sessionStorage` (`rememberFirstTouch`, called once per page by `<FirstTouch>`):
 * no cookie, nothing in `localStorage`, nothing sent anywhere until the visitor submits a form —
 * and it is gone when the tab closes. The sign-up funnels and the lead forms send that first
 * touch, so a visitor who arrived from a campaign and signed up three pages later still carries
 * the campaign. Values the stored first touch lacks are taken from the current page.
 *
 * Referrers are kept without query string or fragment (they can carry e-mail addresses or
 * tokens), and only when they are another site. Only non-empty values are sent; the server trims
 * each to its column.
 */

const UTM_KEYS = ["utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content"] as const;

export type Attribution = Partial<
  Record<
    (typeof UTM_KEYS)[number] | "referral_source" | "promo_code" | "referrer" | "landing_path",
    string
  >
>;

/** The lead forms' hidden source fields (`POST /api/public/v1/leads/`). */
export type LeadSource = Partial<
  Record<(typeof UTM_KEYS)[number] | "referral_code" | "referrer" | "landing_path", string>
>;

export const FIRST_TOUCH_KEY = "numo9.firstTouch";

export function attributionFrom(search: string, referrer = ""): Attribution {
  const params = new URLSearchParams(search);
  const out: Attribution = {};
  for (const key of UTM_KEYS) {
    const value = params.get(key)?.trim();
    if (value) out[key] = value;
  }
  const referral = (params.get("referral_source") ?? params.get("ref"))?.trim();
  if (referral) out.referral_source = referral;
  const promo = (params.get("promo_code") ?? params.get("promo"))?.trim();
  if (promo) out.promo_code = promo;
  if (referrer.trim()) out.referrer = referrer.trim();
  return out;
}

/** `https://a.example/x?q=1#y` → `https://a.example/x`; same-site or unreadable → "". */
export function externalReferrer(referrer: string, ownOrigin: string): string {
  if (!referrer.trim()) return "";
  try {
    const url = new URL(referrer);
    if (url.origin === ownOrigin) return "";
    return `${url.origin}${url.pathname}`;
  } catch {
    return "";
  }
}

function storage(): Storage | null {
  try {
    return typeof window === "undefined" ? null : window.sessionStorage;
  } catch {
    return null; // storage disabled (private mode, policy): attribution falls back to the URL
  }
}

/** The stored first touch of this tab's visit, if any. */
export function firstTouch(store: Storage | null = storage()): Attribution | null {
  const raw = store?.getItem(FIRST_TOUCH_KEY);
  if (!raw) return null;
  try {
    const parsed: unknown = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object") return null;
    const out: Attribution = {};
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof value === "string" && value) out[key as keyof Attribution] = value;
    }
    return out;
  } catch {
    return null;
  }
}

/**
 * Remember the first touch of the visit (browser only): the first call in a tab stores the
 * current page's source and landing path; later calls keep it and return it.
 */
export function rememberFirstTouch(store: Storage | null = storage()): Attribution {
  if (typeof window === "undefined") return {};
  const existing = firstTouch(store);
  if (existing) return existing;
  const { search, pathname, origin } = window.location;
  const touch: Attribution = {
    ...attributionFrom(search, externalReferrer(document.referrer, origin)),
    landing_path: pathname,
  };
  try {
    store?.setItem(FIRST_TOUCH_KEY, JSON.stringify(touch));
  } catch {
    // quota / disabled storage: the visit simply has no stored first touch
  }
  return touch;
}

/** The attribution to send (browser only): the stored first touch, completed by this page's. */
export function currentAttribution(): Attribution {
  if (typeof window === "undefined") return {};
  const here = attributionFrom(
    window.location.search,
    externalReferrer(document.referrer, window.location.origin),
  );
  return { ...here, ...(firstTouch() ?? {}) };
}

/** The lead forms' hidden source fields from the current attribution. */
export function leadSource(attribution: Attribution = currentAttribution()): LeadSource {
  const out: LeadSource = {};
  for (const key of [...UTM_KEYS, "referrer", "landing_path"] as const) {
    const value = attribution[key];
    if (value) out[key] = value;
  }
  if (attribution.referral_source) out.referral_code = attribution.referral_source;
  return out;
}
