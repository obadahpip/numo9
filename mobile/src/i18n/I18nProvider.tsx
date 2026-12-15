/**
 * I18nProvider (Y-01-T10): owns the i18next instance and the current language.
 *
 * Language = `profileLocale` (from GET /api/v1/me) → device → en-CA. `setLanguage()` switches
 * at once and re-renders everything under the provider (react-i18next listens to
 * `languageChanged`); `onLanguageChange` lets the account layer PATCH /api/v1/me {locale}.
 */
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { I18nextProvider, useTranslation } from "react-i18next";

import { resolveMobileLocale, type MobileLocale } from "./contract";
import { createI18n, currentLocale, deviceLocales, type I18nInstance } from "./i18n";

export interface I18nContextValue {
  locale: MobileLocale;
  setLanguage: (locale: MobileLocale) => Promise<void>;
  i18n: I18nInstance;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export interface I18nProviderProps {
  children: ReactNode;
  /** The signed-in user's profile locale (`en-ca` / `fr-ca`); wins over the device. */
  profileLocale?: string | null;
  /** Force a language (tests, previews); wins over the profile. */
  locale?: MobileLocale;
  /** Called after `setLanguage()` switched (e.g. PATCH /api/v1/me). */
  onLanguageChange?: (locale: MobileLocale) => void;
  /** An existing instance (tests); default a new one. */
  instance?: I18nInstance;
}

export function I18nProvider({
  children,
  profileLocale,
  locale: forced,
  onLanguageChange,
  instance,
}: I18nProviderProps) {
  const wanted = forced ?? resolveMobileLocale(deviceLocales(), profileLocale);
  const [i18n] = useState(() => instance ?? createI18n(wanted));
  const [locale, setLocale] = useState<MobileLocale>(() => {
    if (i18n.language !== wanted) void i18n.changeLanguage(wanted);
    return currentLocale(i18n);
  });

  // A new profile locale (sign-in, org switch, edited on the web) or forced locale applies at once.
  useEffect(() => {
    if (wanted !== currentLocale(i18n)) {
      void i18n.changeLanguage(wanted).then(() => setLocale(wanted));
    }
  }, [i18n, wanted]);

  // Keep `locale` in step when something else switches the instance (react-i18next does the same).
  useEffect(() => {
    const sync = () => setLocale(currentLocale(i18n));
    i18n.on("languageChanged", sync);
    return () => i18n.off("languageChanged", sync);
  }, [i18n]);

  const setLanguage = useCallback(
    async (next: MobileLocale) => {
      await i18n.changeLanguage(next);
      setLocale(next);
      onLanguageChange?.(next);
    },
    [i18n, onLanguageChange],
  );

  const value = useMemo(() => ({ locale, setLanguage, i18n }), [locale, setLanguage, i18n]);
  return (
    <I18nextProvider i18n={i18n}>
      <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
    </I18nextProvider>
  );
}

/** `{ locale, setLanguage, i18n }` of the nearest I18nProvider. */
export function useI18n(): I18nContextValue {
  const value = useContext(I18nContext);
  if (!value) throw new Error("useI18n() needs an <I18nProvider> above it");
  return value;
}

/** The current language (`en-CA` / `fr-CA`). */
export function useLocale(): MobileLocale {
  return useI18n().locale;
}

/** `t()` bound to the current language; `keyPrefix` scopes keys (`useT("mobileUi.button")`). */
export function useT(keyPrefix?: string) {
  const { t } = useTranslation(undefined, keyPrefix ? { keyPrefix } : undefined);
  return t;
}
