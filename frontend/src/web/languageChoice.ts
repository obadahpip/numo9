/**
 * Language choice on the public website (X-03-T09) — pure helpers shared by the header / footer
 * toggle and the first-visit suggestion banner.
 *
 * - **Toggle → translated equivalent**: the page's own `<link rel="alternate" hreflang>` tags
 *   (T03) name its translation, so a blog article lands on its translated slug; without one the
 *   address is switched with the localised slug map (`/en/pricing` → `/fr/tarifs`).
 * - **Persistence**: choosing a language (toggle or banner) writes the `numo9_locale` cookie for a
 *   year — the same cookie the app and the root redirect read; the cookie wins over the browser's
 *   Accept-Language everywhere (card edge case "cookie vs Accept-Language conflict").
 * - **Suggestion, never a redirect**: a first visit whose browser languages (`navigator.languages`,
 *   what the browser sends as Accept-Language) prefer the other language gets a dismissible banner;
 *   once a language is chosen (cookie set) it never shows again.
 */
import { LOCALE_COOKIE } from "@/i18n/locales";

import { switchLocalePath, WEB_LOCALES, type WebSegment } from "./locale";

/** The hreflang code of a website language. */
export const HREFLANG_OF: Record<WebSegment, string> = { en: "en-CA", fr: "fr-CA" };

/** The page's translation in `to` from its hreflang alternates, or the slug-mapped address. */
export function translatedHref(
  pathname: string,
  to: WebSegment,
  doc: Pick<Document, "querySelector"> | null = typeof document === "undefined" ? null : document,
): string {
  const link = doc?.querySelector<HTMLLinkElement>(
    `link[rel="alternate"][hreflang="${HREFLANG_OF[to]}"]`,
  );
  const href = link?.getAttribute("href");
  if (href) {
    try {
      const url = new URL(href, "http://site.invalid");
      if (url.pathname === `/${to}` || url.pathname.startsWith(`/${to}/`)) {
        return url.pathname + url.search;
      }
    } catch {
      // fall through to the slug map
    }
  }
  return switchLocalePath(pathname, to);
}

/** The language the visitor chose before (the `numo9_locale` cookie), or null. */
export function chosenLanguage(cookies: string): WebSegment | null {
  const raw = cookies
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(`${LOCALE_COOKIE}=`))
    ?.slice(LOCALE_COOKIE.length + 1)
    .toLowerCase();
  if (!raw) return null;
  if (raw.startsWith("fr")) return "fr";
  if (raw.startsWith("en")) return "en";
  return null;
}

/** Remember the visitor's language for a year, site-wide. */
export function rememberLanguage(
  segment: WebSegment,
  doc: Pick<Document, "cookie"> = document,
): void {
  doc.cookie = `${LOCALE_COOKIE}=${WEB_LOCALES[segment]}; path=/; max-age=31536000; samesite=lax`;
}

/**
 * The language to suggest on a page in `page`, or null: none once a language is chosen (cookie);
 * otherwise the first of the browser's languages that the site has, when it isn't the page's.
 */
export function suggestLanguage({
  page,
  languages,
  cookies,
}: {
  page: WebSegment;
  languages: readonly string[];
  cookies: string;
}): WebSegment | null {
  if (chosenLanguage(cookies) !== null) return null;
  for (const tag of languages) {
    const lang = tag.trim().toLowerCase().split(/[-_]/)[0];
    if (lang === "en" || lang === "fr") return lang === page ? null : lang;
  }
  return null;
}
