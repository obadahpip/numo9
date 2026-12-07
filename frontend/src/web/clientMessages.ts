/**
 * Messages sent to the browser on public website pages (Q-01-T09 performance budget): only the
 * `web`, `common` and `auth` namespaces — website client components (header, counter, funnels
 * with the auth error texts) use nothing else; the full app catalogue is ~600 kB.
 * A website request is one the middleware marked with `x-numo9-locale` (src/web/locale.ts).
 */
import { WEB_LOCALE_HEADER } from "./locale";

export const WEB_CLIENT_NAMESPACES = ["web", "common", "auth"] as const;

type Catalogue = Record<string, unknown>;

export function clientMessagesFor(
  all: Catalogue,
  headerList: { get(name: string): string | null },
): Catalogue {
  if (headerList.get(WEB_LOCALE_HEADER) === null) return all;
  return Object.fromEntries(
    WEB_CLIENT_NAMESPACES.filter((ns) => ns in all).map((ns) => [ns, all[ns]]),
  );
}
