/**
 * Localisation contract of the Phase 7 apps (X-01-T25, ADR-0021; Y-01-T10 builds on it).
 *
 * - Catalogues: mobile/locales/{en-CA,fr-CA}.json — exported from the web app's ICU JSON
 *   (scripts/i18n/export_mobile.py): same keys, same ICU MessageFormat; the app formats them with
 *   i18next + an ICU plugin (or @formatjs/intl) — never by concatenation.
 * - Language: the signed-in user's profile `locale` (GET /api/v1/me, `en-ca` / `fr-ca`) first,
 *   then the device's preferred languages from expo-localization `getLocales()` (any `fr` →
 *   fr-CA, any `en` → en-CA, in the device's order), else en-CA — the web app's precedence
 *   (profile → browser → default). Changing it in the app = PATCH /api/v1/me {locale}.
 * - Formats: amounts, dates and times with @numo9/i18n-format (the shared fixture file keeps
 *   them identical to the web app and the PDFs).
 * - Missing message: the English text, never the key (`fallbackLng: "en-CA"`), and the same
 *   report as the web app (POST /api/v1/i18n/missing-key).
 */

export type MobileLocale = "en-CA" | "fr-CA";
export const MOBILE_LOCALES: readonly MobileLocale[] = ["en-CA", "fr-CA"];
export const FALLBACK_LOCALE: MobileLocale = "en-CA";

/** The part of expo-localization's `Locale` the contract reads. */
export interface DeviceLocale {
  languageTag: string;
  languageCode: string | null;
}

function supported(tag: string | null | undefined): MobileLocale | null {
  const language = (tag ?? "").trim().replace("_", "-").split("-")[0]!.toLowerCase();
  if (language === "fr") return "fr-CA";
  if (language === "en") return "en-CA";
  return null;
}

/** Profile locale → device languages (expo-localization order) → en-CA. */
export function resolveMobileLocale(
  device: readonly DeviceLocale[],
  profileLocale?: string | null,
): MobileLocale {
  const fromProfile = supported(profileLocale);
  if (fromProfile) return fromProfile;
  for (const entry of device) {
    const found = supported(entry.languageCode ?? entry.languageTag);
    if (found) return found;
  }
  return FALLBACK_LOCALE;
}

/** The API's form of a locale (`fr-CA` → `fr-ca`) for PATCH /api/v1/me. */
export function apiLocale(locale: MobileLocale): "en-ca" | "fr-ca" {
  return locale === "fr-CA" ? "fr-ca" : "en-ca";
}

export type Catalogue = { [key: string]: string | Catalogue };

/** i18next resources for both locales (`{ "fr-CA": { translation: … } }`). */
export function i18nextResources(
  catalogues: Record<MobileLocale, Catalogue>,
): Record<MobileLocale, { translation: Catalogue }> {
  return {
    "en-CA": { translation: catalogues["en-CA"] },
    "fr-CA": { translation: catalogues["fr-CA"] },
  };
}
