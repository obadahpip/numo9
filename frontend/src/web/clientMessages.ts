/**
 * Messages sent to the browser.
 * - Public website pages (Q-01-T09 performance budget): only the `web`, `common` and `auth`
 *   namespaces — website client components (header, counter, funnels with the auth error texts)
 *   use nothing else. A website request is one the middleware marked with `x-numo9-locale`
 *   (src/web/locale.ts).
 * - App pages (X-01-T10): only the message units of the page's route segment
 *   (src/i18n/routeMessages.ts), from the `x-numo9-path` header the middleware sets.
 */
import { messagesForPath, PATH_HEADER, routeSplitEnabled } from "@/i18n/routeMessages";

import { WEB_LOCALE_HEADER } from "./locale";

export const WEB_CLIENT_NAMESPACES = ["web", "common", "auth"] as const;

type Catalogue = Record<string, unknown>;

export function clientMessagesFor(
  all: Catalogue,
  headerList: { get(name: string): string | null },
  split: boolean = routeSplitEnabled(),
): Catalogue {
  if (headerList.get(WEB_LOCALE_HEADER) === null) {
    return split ? messagesForPath(all, headerList.get(PATH_HEADER)) : all;
  }
  return Object.fromEntries(
    WEB_CLIENT_NAMESPACES.filter((ns) => ns in all).map((ns) => [ns, all[ns]]),
  );
}
