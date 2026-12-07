import type { CaptchaProvider } from "@/security/csp";

/** CAPTCHA widget settings of the lead forms (Q-02-T07): provider + public site key. */
export interface CaptchaConfig {
  provider: CaptchaProvider;
  siteKey: string;
}

/** The page's CAPTCHA settings from the environment (server components only). */
export function captchaConfig(
  provider = process.env.NUMO9_CAPTCHA_PROVIDER,
  siteKey = process.env.NUMO9_CAPTCHA_SITE_KEY,
): CaptchaConfig | null {
  const name = provider?.trim().toLowerCase();
  const key = siteKey?.trim();
  if (!key || (name !== "turnstile" && name !== "hcaptcha")) return null;
  return { provider: name, siteKey: key };
}
