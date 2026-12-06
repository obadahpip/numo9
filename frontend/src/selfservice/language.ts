/**
 * Employee language default (M-06-T12): self-service opens in the employee's language — the
 * worker record's EN / FR (`me.worker.language`, the language of their stubs, slips and letters)
 * — unless the person already chose one (the `numo9_locale` cookie is set). The cookie is written
 * once and the page reloads in that language; choosing another language later wins.
 */
import { LOCALE_COOKIE, type AppLocale } from "@/i18n/locales";

/** `fr-ca` / `en-ca` (backend Locale) → the web app's locale. */
export function appLocale(language: string): "en-CA" | "fr-CA" {
  return language.toLowerCase().startsWith("fr") ? "fr-CA" : "en-CA";
}

/** The locale to switch to, or null (already chosen, or already in that language). */
export function employeeLocale(
  language: string | undefined,
  current: AppLocale | string,
  cookies: string,
): "en-CA" | "fr-CA" | null {
  if (!language) return null;
  const chosen = cookies.split(";").some((part) => part.trim().startsWith(`${LOCALE_COOKIE}=`));
  if (chosen) return null;
  const wanted = appLocale(language);
  return wanted === current ? null : wanted;
}

/** Write the cookie (one year, whole site) and reload when the employee's language differs. */
export function applyEmployeeLocale(
  language: string | undefined,
  current: AppLocale | string,
  doc: Pick<Document, "cookie"> = document,
  reload: () => void = () => window.location.reload(),
): boolean {
  const wanted = employeeLocale(language, current, doc.cookie);
  if (!wanted) return false;
  doc.cookie = `${LOCALE_COOKIE}=${wanted}; path=/; max-age=31536000; samesite=lax`;
  reload();
  return true;
}
