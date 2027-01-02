import Link from "next/link";
import { headers } from "next/headers";

import { getFormatMessage } from "@/i18n/server";
import { errorMessages as m } from "@/web/errors/messages";
import { KEY_PAGES, SITE_PAGES } from "@/web/errors/pages";
import { SiteSearch } from "@/web/errors/SiteSearch";
import { segmentForLocale, WEB_LOCALE_HEADER, webPath } from "@/web/locale";
import { Eyebrow, PageHero, Section } from "@/web/ui";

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
      <PageHero
        id="not-found-title"
        tone="sun"
        before={<Eyebrow>{fm(m.notFoundCode)}</Eyebrow>}
        title={fm(m.notFoundTitle)}
        lead={fm(m.notFoundBody)}
      >
        <SiteSearch segment={segment} />
      </PageHero>
      <Section labelledBy="not-found-links">
        <h2 id="not-found-links" className="site-title text-2xl">
          {fm(m.keyLinks)}
        </h2>
        <ul className="mt-4 grid gap-3 md:grid-cols-2 lg:grid-cols-3" data-testid="key-links">
          {keys.map((page) => (
            <li key={page.path}>
              <Link
                href={webPath(segment, page.path)}
                data-tone="sun"
                className="n9-press flex min-h-16 items-center rounded-2xl bg-tone-tint px-5 text-lg font-semibold hover:bg-tone-note"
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
