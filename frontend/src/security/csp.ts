/**
 * Content Security Policy with per-request nonces (S-03-T02).
 *
 * The middleware creates a fresh nonce for every page request and sends this policy; Next.js
 * reads the nonce from the request's CSP header and puts it on its own inline scripts. The only
 * third party allowed is Stripe (Elements / Checkout, U-04; Connect embedded onboarding, P-01);
 * everything else is same-origin.
 * Violations are reported to `/api/csp-report` (`report-uri`).
 *
 * Stripe's required sources: https://docs.stripe.com/security/guide#content-security-policy
 */
export const STRIPE_SOURCES = {
  // connect-js.stripe.com: Connect embedded components (online-payments onboarding, P-01-T14).
  script: ["https://js.stripe.com", "https://*.js.stripe.com", "https://connect-js.stripe.com"],
  frame: [
    "https://js.stripe.com",
    "https://*.js.stripe.com",
    "https://hooks.stripe.com",
    "https://connect-js.stripe.com",
  ],
  connect: ["https://api.stripe.com"],
  img: ["https://*.stripe.com"],
} as const;

/**
 * CAPTCHA widget of the website's lead forms (Q-02-T07), only when a provider is configured
 * (`NUMO9_CAPTCHA_PROVIDER` + site key): Cloudflare Turnstile or hCaptcha.
 * https://developers.cloudflare.com/turnstile/reference/content-security-policy/ ·
 * https://docs.hcaptcha.com/#content-security-policy-settings
 */
export type CaptchaProvider = "turnstile" | "hcaptcha";

export const CAPTCHA_SOURCES: Record<
  CaptchaProvider,
  { script: string[]; frame: string[]; connect: string[]; style: string[] }
> = {
  turnstile: {
    script: ["https://challenges.cloudflare.com"],
    frame: ["https://challenges.cloudflare.com"],
    connect: [],
    style: [],
  },
  hcaptcha: {
    script: ["https://hcaptcha.com", "https://*.hcaptcha.com"],
    frame: ["https://hcaptcha.com", "https://*.hcaptcha.com"],
    connect: ["https://hcaptcha.com", "https://*.hcaptcha.com"],
    style: ["https://hcaptcha.com", "https://*.hcaptcha.com"],
  },
};

/** `NUMO9_CAPTCHA_PROVIDER` → the provider, or null (no CAPTCHA, no extra sources). */
export function captchaProvider(value: string | undefined): CaptchaProvider | null {
  const name = value?.trim().toLowerCase();
  return name === "turnstile" || name === "hcaptcha" ? name : null;
}

export const CSP_REPORT_PATH = "/api/csp-report";

export type CspMode = "enforce" | "report-only";

export interface CspOptions {
  nonce: string;
  /** `next dev` needs 'unsafe-eval' (React Refresh); never in a production build. */
  dev?: boolean;
  /** Extra origins the app calls, e.g. the API origin `https://api.numo9.ca`. */
  connectSrc?: readonly string[];
  /**
   * Origins of the files bucket (A-06): uploads are POSTed straight to it and previews load
   * from its signed URLs, so it is allowed for connect-src and img-src.
   */
  storageSrc?: readonly string[];
  /** The lead forms' CAPTCHA provider (Q-02-T07); its sources are added only when set. */
  captcha?: CaptchaProvider | null;
}

/** 128 random bits, base64 — a new value for every response. */
export function generateNonce(): string {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary);
}

export function cspDirectives({
  nonce,
  dev = false,
  connectSrc = [],
  storageSrc = [],
  captcha = null,
}: CspOptions) {
  const n = `'nonce-${nonce}'`;
  const c = captcha ? CAPTCHA_SOURCES[captcha] : { script: [], frame: [], connect: [], style: [] };
  return {
    "default-src": ["'self'"],
    "script-src": [
      "'self'",
      n,
      ...STRIPE_SOURCES.script,
      ...c.script,
      ...(dev ? ["'unsafe-eval'"] : []),
    ],
    "style-src": ["'self'", n, ...c.style],
    // React renders `style` attributes (virtualised grids, positioning); no inline <style>.
    "style-src-attr": ["'unsafe-inline'"],
    "img-src": ["'self'", "data:", "blob:", ...STRIPE_SOURCES.img, ...storageSrc],
    "font-src": ["'self'", "data:"],
    "connect-src": [
      "'self'",
      ...STRIPE_SOURCES.connect,
      ...c.connect,
      ...connectSrc,
      ...storageSrc,
      ...(dev ? ["ws:"] : []),
    ],
    // blob: — PDF previews (D-03a-T15): the PDF is fetched from the API and shown from a blob
    // URL, since the API's own responses can't be framed (frame-ancestors 'none').
    "frame-src": ["blob:", ...STRIPE_SOURCES.frame, ...c.frame],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
    // report-uri only: browsers send it at once. (With `report-to` as well, Chrome switches to
    // the Reporting API, which batches reports for up to a minute.) The endpoint also accepts
    // Reporting API bodies for when report-to is added.
    "report-uri": [CSP_REPORT_PATH],
  } satisfies Record<string, readonly string[]>;
}

export function buildCsp(options: CspOptions): string {
  return Object.entries(cspDirectives(options))
    .map(([name, values]) => `${name} ${values.join(" ")}`)
    .join("; ");
}

/** `NUMO9_CSP_MODE=report-only` for the first week on a new environment (plan risk), else enforce. */
export function cspMode(value: string | undefined): CspMode {
  return value?.trim().toLowerCase() === "report-only" ? "report-only" : "enforce";
}

export function cspHeaderName(mode: CspMode): string {
  return mode === "report-only" ? "Content-Security-Policy-Report-Only" : "Content-Security-Policy";
}

/**
 * Origins from `NUMO9_CSP_CONNECT_SRC` / `NUMO9_CSP_STORAGE_SRC` (comma-separated); only
 * `https://` origins are kept.
 */
export function connectSources(value: string | undefined): string[] {
  return (value ?? "")
    .split(",")
    .map((origin) => origin.trim())
    .filter((origin) => /^https:\/\/[a-z0-9.-]+(:\d+)?$/i.test(origin));
}

/** The origin of the analytics endpoint (`NUMO9_ANALYTICS_URL`, https only) for connect-src. */
export function analyticsOrigin(value: string | undefined): string[] {
  try {
    const url = new URL(value?.trim() ?? "");
    return url.protocol === "https:" ? [url.origin] : [];
  } catch {
    return [];
  }
}
