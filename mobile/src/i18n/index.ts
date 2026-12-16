export {
  FALLBACK_LOCALE,
  MOBILE_LOCALES,
  apiLocale,
  resolveMobileLocale,
  type Catalogue,
  type DeviceLocale,
  type MobileLocale,
} from "./contract";
export { CATALOGUES, RESOURCES, catalogueMessage } from "./catalogues";
export {
  createI18n,
  currentLocale,
  deviceLocales,
  initialLocale,
  isMobileLocale,
  setMissingKeyReporter,
  type I18nInstance,
} from "./i18n";
export {
  I18nProvider,
  useI18n,
  useLocale,
  useT,
  type I18nContextValue,
  type I18nProviderProps,
} from "./I18nProvider";
