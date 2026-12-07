import Link from "next/link";
import { headers } from "next/headers";

import { getFormatMessage } from "@/i18n/server";
import { errorMessages as m } from "@/web/errors/messages";
import { KEY_PAGES, SITE_PAGES } from "@/web/errors/pages";
import { SiteSearch } from "@/web/errors/SiteSearch";
import { segmentForLocale, WEB_LOCALE_HEADER, webPath } from "@/web/locale";
import { Section } from "@/web/ui";

/**
 * Website 404 (Q-01-T20): never a dead end — a search over the site's pages and six key links,
 * inside the website header and footer. Rendered for unknown paths under /en and /fr.
 */
export default async function WebNotFound() {
  const [fm, headerList] = await Promise.all([getFormatMessage(), headers()]);
  const segment = segmentForLocale(headerList.get(WEB_LOCALE_HEADER) ?? "en-CA");
  const keys = KEY_PAGES.map((path) => SITE_PAGES.find((p) => p.path === path)!).filter(Boolean);
  return (
    <main id="main" tabIndex={-1} className="flex-1 outline-none" data-testid="web-not-found">
      <Section labelledBy="not-found-title">
        <p className="text-web-eyebrow font-bold tracking-[0.08em] text-fg-accent-strong uppercase">
          {fm(m.notFoundCode)}
        </p>
        <h1
          id="not-found-title"
          className="mt-3 text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.notFoundTitle)}
        </h1>
        <p className="mt-4 max-w-2xl text-lg text-web-text-muted">{fm(m.notFoundBody)}</p>
        <div className="mt-8">
          <SiteSearch segment={segment} />
        </div>
        <h2 className="mt-10 text-xl font-bold">{fm(m.keyLinks)}</h2>
        <ul className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3" data-testid="key-links">
          {keys.map((page) => (
            <li key={page.path}>
              <Link
                href={webPath(segment, page.path)}
                className="flex min-h-12 items-center rounded-lg border border-web-rule bg-web-mist px-4 font-semibold hover:border-web-text focus-visible:outline-2 focus-visible:outline-web-focus"
              >
                {fm(page.label)}
              </Link>
            </li>
          ))}
        </ul>
      </Section>
    </main>
  );
}
