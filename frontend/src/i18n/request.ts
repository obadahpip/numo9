/**
 * next-intl request configuration (A-10-T13): locale from the `numo9_locale` cookie or the
 * browser's Accept-Language; ICU catalogues from `frontend/messages/<locale>.json`. No locale in
 * the URL: `/o/:org/…` stays the same in every language. Public website pages (`/en/…`, `/fr/…`,
 * Q-01-T05) are the exception: the middleware passes their URL language in `x-numo9-locale`, which
 * wins over the cookie.
 */
import { cookies, headers } from "next/headers";
import { getRequestConfig } from "next-intl/server";

import { WEB_LOCALE_HEADER } from "@/web/locale";

import {
  LOCALE_COOKIE,
  LOCALES,
  PSEUDO_LOCALE,
  pseudoLocaleEnabled,
  resolveLocale,
  type AppLocale,
} from "./locales";
import { loadMessages } from "./messages";

export default getRequestConfig(async () => {
  const [cookieStore, headerList] = await Promise.all([cookies(), headers()]);
  const locale =
    webLocale(headerList.get(WEB_LOCALE_HEADER)) ??
    resolveLocale({
      cookie: cookieStore.get(LOCALE_COOKIE)?.value,
      acceptLanguage: headerList.get("accept-language"),
      pseudo: pseudoLocaleEnabled(),
    });
  return {
    locale,
    messages: await loadMessages(locale),
    timeZone: "America/Toronto",
  };
});

/** The website locale set by the middleware, when it is one we serve. */
function webLocale(value: string | null): AppLocale | null {
  if (value === null) return null;
  if ((LOCALES as readonly string[]).includes(value)) return value as AppLocale;
  return value === PSEUDO_LOCALE && pseudoLocaleEnabled() ? PSEUDO_LOCALE : null;
}
