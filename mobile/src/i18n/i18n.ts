/**
 * i18next + ICU MessageFormat on the shared catalogues (Y-01-T10, contract.ts).
 *
 * - `createI18n(locale)` — a ready (synchronously initialised) i18next instance; the app makes
 *   one in `I18nProvider`, tests get a fresh one per render.
 * - Language: `initialLocale(profileLocale)` = profile → device (expo-localization) → en-CA.
 * - Missing message: the en-CA text (`fallbackLng`); a key missing everywhere is passed to the
 *   reporter set with `setMissingKeyReporter` (the API layer posts it like the web app).
 */
import { getLocales } from "expo-localization";
import i18next, { type i18n as I18nInstance } from "i18next";
import ICU from "i18next-icu";

import { RESOURCES } from "./catalogues";
import {
  FALLBACK_LOCALE,
  MOBILE_LOCALES,
  resolveMobileLocale,
  type DeviceLocale,
  type MobileLocale,
} from "./contract";

export type { I18nInstance };

type MissingKeyReporter = (key: string, locale: MobileLocale) => void;
let reporter: MissingKeyReporter | null = null;

/** Called once per missing key and locale (e.g. POST /api/v1/i18n/missing-key). */
export function setMissingKeyReporter(next: MissingKeyReporter | null): void {
  reporter = next;
}

/** The phone's preferred languages, in order (expo-localization). */
export function deviceLocales(): DeviceLocale[] {
  try {
    return getLocales().map(({ languageTag, languageCode }) => ({ languageTag, languageCode }));
  } catch {
    return [];
  }
}

/** Profile `locale` (`fr-ca`) → device languages → en-CA. */
export function initialLocale(profileLocale?: string | null): MobileLocale {
  return resolveMobileLocale(deviceLocales(), profileLocale);
}

export function isMobileLocale(value: unknown): value is MobileLocale {
  return typeof value === "string" && (MOBILE_LOCALES as readonly string[]).includes(value);
}

export function createI18n(locale: MobileLocale = FALLBACK_LOCALE): I18nInstance {
  const instance = i18next.createInstance();
  const reported = new Set<string>();
  instance.use(ICU);
  void instance.init({
    initAsync: false,
    resources: RESOURCES,
    lng: locale,
    fallbackLng: FALLBACK_LOCALE,
    supportedLngs: [...MOBILE_LOCALES],
    load: "currentOnly",
    interpolation: { escapeValue: false },
    returnNull: false,
    returnEmptyString: false,
    saveMissing: true,
    missingKeyHandler: (_lngs, _ns, key) => {
      const current = isMobileLocale(instance.language) ? instance.language : FALLBACK_LOCALE;
      const id = `${current}|${key}`;
      if (reported.has(id)) return;
      reported.add(id);
      reporter?.(key, current);
    },
    react: { useSuspense: false },
  });
  return instance;
}

/** The instance's current language as a MobileLocale. */
export function currentLocale(instance: I18nInstance): MobileLocale {
  return isMobileLocale(instance.language) ? instance.language : FALLBACK_LOCALE;
}
