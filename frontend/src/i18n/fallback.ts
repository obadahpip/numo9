/**
 * Runtime fallback for missing messages (X-01-T19, ADR-0021): a message missing (or empty) in the
 * active catalogue renders its English source text — the descriptor's `defaultMessage`, which
 * every descriptor carries (lint-enforced) — never the raw key. In the browser, the first miss
 * per key and route in a session is reported (`POST /api/v1/i18n/missing-key` → Sentry event
 * `missing_i18n_key`, rate-limited by the backend); on the server it is logged.
 */
import { createTranslator } from "next-intl";

export const MISSING_KEY_URL = "/api/v1/i18n/missing-key";
/** At most this many reports per page session. */
export const MAX_REPORTS = 20;

interface Descriptor {
  id: string;
  defaultMessage: string;
}

type Values = Record<string, string | number | Date>;

interface Translator {
  (key: never, values?: never): string;
  has(key: never): boolean;
  raw(key: never): unknown;
}

const reported = new Set<string>();

/** Format the English source text of a descriptor (ICU, en-CA). */
export function formatEnglish(descriptor: Descriptor, values?: Values): string {
  const t = createTranslator({
    locale: "en-CA",
    messages: { fallback: { message: descriptor.defaultMessage } },
  });
  return t("fallback.message", values as never);
}

/** Whether the active catalogue has a non-empty message for `id`. */
export function hasMessage(t: Translator, id: string): boolean {
  if (!t.has(id as never)) return false;
  const raw = t.raw(id as never);
  return typeof raw === "string" && raw.trim() !== "";
}

export function reportMissingKey(key: string, locale: string): void {
  if (typeof window === "undefined") {
    console.warn(JSON.stringify({ event: "missing_i18n_key", key, locale }));
    return;
  }
  const route = window.location.pathname;
  const marker = `${locale}|${key}|${route}`;
  if (reported.has(marker) || reported.size >= MAX_REPORTS) return;
  reported.add(marker);
  const body = JSON.stringify({ key, route, locale });
  try {
    if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
      navigator.sendBeacon(MISSING_KEY_URL, new Blob([body], { type: "application/json" }));
      return;
    }
    void fetch(MISSING_KEY_URL, {
      method: "POST",
      body,
      keepalive: true,
      headers: { "Content-Type": "application/json" },
    }).catch(() => undefined);
  } catch {
    // Reporting never breaks rendering.
  }
}

/** The message in the active locale, else its English source text (reported). */
export function formatWithFallback(
  t: Translator,
  locale: string,
  descriptor: Descriptor,
  values?: Values,
): string {
  if (t.has(descriptor.id as never)) {
    const text = t(descriptor.id as never, values as never);
    if (text !== "") return text;
  }
  reportMissingKey(descriptor.id, locale);
  return formatEnglish(descriptor, values);
}

/** Test helper: forget what was reported. */
export function resetReported(): void {
  reported.clear();
}
