import "@/web/content/register";

import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import { getFormatMessage } from "@/i18n/server";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { isLegalDoc, LEGAL_DOCS, legalSlug, type LegalDoc } from "@/web/content/pages";
import { legalMessages as m } from "@/web/legal/messages";
import { isWebSegment, webPath, WEB_LOCALES, type WebSegment } from "@/web/locale";
import { LEGAL_LINKS } from "@/web/nav";
import { longDate } from "@/web/resources/date";
import { Eyebrow, Section } from "@/web/ui";
import { EnglishOnly } from "@/web/content/EnglishOnly";
import { alternatesFor, cmsPagePaths, englishOnlyAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { breadcrumbList } from "@/web/seo/jsonld";

interface Params {
  params: Promise<{ locale: string; doc: string }>;
}

/** The five legal pages only (Terms, Privacy, Acceptable use, Cookies, Security). */
export const dynamicParams = false;

export function generateStaticParams() {
  return LEGAL_DOCS.map((doc) => ({ doc }));
}

async function resolve(params: Params["params"]) {
  const { locale, doc } = await params;
  if (!isLegalDoc(doc)) notFound();
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  const link = LEGAL_LINKS.find((l) => l.path === `/legal/${doc}`)!;
  const page = await contentSource().page(segment, legalSlug(doc));
  // French text not published yet but English is: show English with a notice (X-03).
  const english =
    page === null && segment === "fr" ? await contentSource().page("en", legalSlug(doc)) : null;
  return { segment, doc: doc as LegalDoc, link, page, english };
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const [{ segment, doc, page, link, english }, fm] = await Promise.all([
    resolve(params),
    getFormatMessage(),
  ]);
  const path = `/legal/${doc}`;
  const shown = page ?? english;
  return {
    title: shown?.meta_title || fm(link.label),
    description: shown?.meta_description || undefined,
    // hreflang only to the languages whose text is published (X-03-T03); English-only → the
    // English page is canonical; no text at all → the page's own address
    alternates: english
      ? englishOnlyAlternates(webPath("en", path))
      : page
        ? alternatesFor(segment, cmsPagePaths(segment, path, page))
        : { canonical: webPath(segment, path) },
    // a page without its final text in this language is never indexed
    robots: !page || page.preview ? { index: false, follow: true } : undefined,
  };
}

/**
 * Legal page template (Q-01-T19) ×5: the CMS page `legal-<doc>` (rich text written by the client)
 * in the page's language, its title as h1, "Last updated" from the publication date, and the
 * legal pages navigation. Legal text is published only once the client supplies it (Q-03 seed:
 * drafts until then) — meanwhile the page says it is being finalised (noindex) instead of a 404,
 * so the footer's legal links are never dead ends.
 */
export default async function LegalPage({ params }: Params) {
  const [{ segment, doc, link, page, english }, fm] = await Promise.all([
    resolve(params),
    getFormatMessage(),
  ]);
  const path = webPath(segment, `/legal/${doc}`);
  const englishPath = webPath("en", `/legal/${doc}`);
  const crumbs = breadcrumbList([
    { name: "Numo9", path: webPath(segment, "/") },
    { name: fm(link.label), path },
  ]);
  return (
    <main
      id="main"
      tabIndex={-1}
      className="outline-none"
      data-source={page ? "cms" : english ? "english-only" : "pending"}
      data-legal={doc}
    >
      {page ? <JsonLd data={crumbs} /> : null}
      <Section surface="mist" labelledBy="legal-heading" testId="legal-hero">
        <Eyebrow>{fm(m.eyebrow)}</Eyebrow>
        <h1
          id="legal-heading"
          className="mt-3 max-w-4xl text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {page?.title ?? fm(link.label)}
        </h1>
        {page?.published_at ? (
          <p className="mt-4 text-web-text-muted" data-testid="legal-updated">
            {fm(m.updated, { date: longDate(page.published_at, WEB_LOCALES[segment]) })}
          </p>
        ) : null}
      </Section>
      {page ? (
        <CmsSections page={page} fm={fm} path={path} />
      ) : english ? (
        <EnglishOnly fm={fm} englishHref={englishPath}>
          <CmsSections page={english} fm={fm} path={englishPath} />
        </EnglishOnly>
      ) : (
        <Section labelledBy="legal-pending" testId="legal-pending">
          <div
            role="status"
            className="max-w-3xl rounded-web-card border border-web-rule p-6 md:p-8"
          >
            <h2 id="legal-pending" className="text-2xl font-bold">
              {fm(m.pendingTitle)}
            </h2>
            <p className="mt-2 text-web-text-muted">{fm(m.pendingBody)}</p>
            <Link
              href={webPath(segment, "/contact")}
              className="mt-4 inline-block font-semibold text-web-link underline"
            >
              {fm(m.contact)}
            </Link>
          </div>
        </Section>
      )}
      <Section surface="mist" labelledBy="legal-nav">
        <nav aria-labelledby="legal-nav">
          <h2 id="legal-nav" className="text-xl font-bold">
            {fm(m.otherPages)}
          </h2>
          <ul className="mt-4 flex flex-wrap gap-x-6 gap-y-2">
            {LEGAL_LINKS.map((l) => {
              const href = webPath(segment, l.path);
              return (
                <li key={l.path}>
                  <Link
                    href={href}
                    aria-current={href === path ? "page" : undefined}
                    className={`inline-flex min-h-11 items-center font-semibold underline ${href === path ? "text-web-text" : "text-web-link"}`}
                  >
                    {fm(l.label)}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>
      </Section>
    </main>
  );
}
