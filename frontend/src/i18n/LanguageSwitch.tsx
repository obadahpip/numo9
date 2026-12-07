"use client";

/**
 * Top-bar language switcher (X-01-T11): `EN | FR` (and `XA`, the pseudo-locale, outside
 * production — X-01-T17). One click or `Alt+L`:
 * 1. the `numo9_locale` cookie is written (the next-intl request config reads it);
 * 2. a signed-in user's profile is saved (`PATCH /api/v1/me {locale}`) — emails, PDFs and API
 *    messages follow it; signed out, the cookie alone decides (401/403 are not errors);
 * 3. `router.refresh()` re-renders the server components in the new language **without a page
 *    load**: client state — a draft invoice's fields, an open dialog — is kept.
 * On a failed save the cookie is put back and an alert says so (bottom of the screen, 8 s).
 */
import { LanguageSwitcher, type LanguageOption } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState, useTransition } from "react";

import { apiRequest } from "@/auth/client";
import { defineMessages, useFormatMessage } from "@/i18n";

import { LOCALE_COOKIE, LOCALES, PSEUDO_LOCALE, type AppLocale } from "./locales";

const messages = defineMessages({
  label: {
    id: "shell.language.label",
    defaultMessage: "Language",
    description: "Accessible name of the top-bar language switcher (EN | FR)",
  },
  failed: {
    id: "shell.language.failed",
    defaultMessage: "Your language couldn't be saved. Verify your connection and try again.",
    description: "Toast when saving the chosen language to the profile fails",
  },
});

/** Each language named in itself (never translated): screen readers read it with its `lang`. */
export const LANGUAGE_NAMES: Record<AppLocale, string> = {
  "en-CA": "English (Canada)",
  "fr-CA": "Français (Canada)",
  "en-XA": "[Ƥšéûðö ~~]",
};

const OPTIONS: Record<AppLocale, LanguageOption> = {
  "en-CA": { value: "en-CA", short: "EN", name: LANGUAGE_NAMES["en-CA"] },
  "fr-CA": { value: "fr-CA", short: "FR", name: LANGUAGE_NAMES["fr-CA"] },
  "en-XA": { value: "en-XA", short: "XA", name: LANGUAGE_NAMES["en-XA"] },
};

export const ME_URL = "/api/v1/me";

export function writeLocaleCookie(locale: string, doc: Document = document): void {
  doc.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
}

/** The other app language for `Alt+L` (the pseudo-locale toggles back to English). */
export function toggled(locale: string): AppLocale {
  return locale === "en-CA" ? "fr-CA" : "en-CA";
}

export function languageOptions(pseudo: boolean): LanguageOption[] {
  const codes: AppLocale[] = pseudo ? [...LOCALES, PSEUDO_LOCALE] : [...LOCALES];
  return codes.map((code) => OPTIONS[code]);
}

/**
 * Whether this deployment offers the pseudo-locale: the root layout marks `<html
 * data-pseudo-locale="1">` from the server's NUMO9_PSEUDO_LOCALE / NODE_ENV (X-01-T17), so one
 * image serves staging (on) and production (off) without a build-time flag.
 */
export function pseudoOffered(doc: Document | undefined = globalThis.document): boolean {
  return doc?.documentElement.dataset.pseudoLocale === "1";
}

export function LanguageSwitch({ pseudo }: { pseudo?: boolean }) {
  const [offered, setOffered] = useState(pseudo ?? false);
  useEffect(() => {
    if (pseudo === undefined) setOffered(pseudoOffered());
  }, [pseudo]);
  const locale = useLocale();
  const router = useRouter();
  const fm = useFormatMessage();
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [pending, startTransition] = useTransition();

  const choose = useCallback(
    async (next: string) => {
      if (next === locale || saving) return;
      setSaving(true);
      setFailed(false);
      writeLocaleCookie(next);
      if (next !== PSEUDO_LOCALE) {
        const result = await apiRequest(ME_URL, {
          method: "PATCH",
          body: { locale: next.toLowerCase() },
        });
        if (result.status !== 200 && result.status !== 401 && result.status !== 403) {
          writeLocaleCookie(locale);
          setSaving(false);
          setFailed(true);
          return;
        }
      }
      setSaving(false);
      startTransition(() => router.refresh());
    },
    [locale, saving, router],
  );

  useEffect(() => {
    if (!failed) return;
    const timer = setTimeout(() => setFailed(false), 8000);
    return () => clearTimeout(timer);
  }, [failed]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey && !event.ctrlKey && !event.metaKey && event.code === "KeyL") {
        event.preventDefault();
        void choose(toggled(locale));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [choose, locale]);

  return (
    <>
      <LanguageSwitcher
        label={fm(messages.label)}
        options={languageOptions(offered)}
        value={locale}
        onChange={(next) => void choose(next)}
        busy={saving || pending}
        shortcut="Alt+L"
      />
      {failed ? (
        <p
          role="alert"
          className="fixed inset-x-0 bottom-4 z-50 mx-auto w-fit max-w-[90vw] rounded-md bg-surface-inverse px-4 py-2 text-sm text-fg-inverse shadow-lg"
        >
          {fm(messages.failed)}
        </p>
      ) : null}
    </>
  );
}
