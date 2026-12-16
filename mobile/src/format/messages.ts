/** ICU messages of the catalogues for pure formatters (no React, no i18next instance needed). */
import { IntlMessageFormat } from "intl-messageformat";

import { catalogueMessage, FALLBACK_LOCALE, type MobileLocale } from "@/i18n";

const cache = new Map<string, IntlMessageFormat>();

export function message(
  locale: MobileLocale,
  key: string,
  values: Record<string, string | number> = {},
): string {
  const id = `${locale}|${key}`;
  let format = cache.get(id);
  if (!format) {
    const text = catalogueMessage(locale, key) ?? catalogueMessage(FALLBACK_LOCALE, key);
    if (text === undefined) throw new Error(`Missing catalogue message ${key}`);
    format = new IntlMessageFormat(text, locale);
    cache.set(id, format);
  }
  return String(format.format(values));
}
