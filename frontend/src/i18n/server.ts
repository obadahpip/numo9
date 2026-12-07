/** Message API for async server components and metadata (A-10-T13). */
import { getLocale, getTranslations } from "next-intl/server";

import { formatWithFallback } from "./fallback";
import type { FormatMessage } from "./index";

/** Formatter for async server components; English fallback for a missing message (X-01-T19). */
export async function getFormatMessage(): Promise<FormatMessage> {
  const [t, locale] = await Promise.all([getTranslations(), getLocale()]);
  return (descriptor, values) => formatWithFallback(t as never, locale, descriptor, values);
}
