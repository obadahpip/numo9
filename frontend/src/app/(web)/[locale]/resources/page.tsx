import "@/web/content/register";

import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { contentSource } from "@/web/content";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { resourcesMessages as m } from "@/web/resources/messages";
import { longDate } from "@/web/resources/date";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { ButtonLink, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return {
    title: fm(m.title),
    description: fm(m.lead),
    alternates: webAlternates(segment, "/resources"),
  };
}

interface Props {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ page?: string | string[] }>;
}

/**
 * Resources / blog list (Q-01-T19): the CMS's published articles in the page's language, newest
 * first, 12 per page (`?page=2`), from the public content API (ISR 60 s, revalidated on publish).
 * No article yet, or the CMS unreachable → an honest empty state with the demo, never an error.
 */
export default async function ResourcesPage({ params, searchParams }: Props) {
  const [{ locale }, query, fm] = await Promise.all([params, searchParams, getFormatMessage()]);
  const segment = isWebSegment(locale) ? locale : "en";
  const raw = Array.isArray(query.page) ? query.page[0] : query.page;
  const pageNo = raw && /^\d{1,4}$/.test(raw) && Number(raw) > 0 ? Number(raw) : 1;
  const list = await contentSource().posts(segment, pageNo);
  const posts = list?.results ?? [];
  const here = webPath(segment, "/resources");
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <Section labelledBy="resources-heading" testId="resources-list">
        <h1
          id="resources-heading"
          className="text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.title)}
        </h1>
        <p className="mt-6 max-w-2xl text-web-lead text-web-text-muted">{fm(m.lead)}</p>
        {posts.length === 0 ? (
          <div
            data-testid="resources-empty"
            className="mt-10 rounded-web-card border border-web-rule bg-web-mist p-8"
          >
            <h2 className="text-2xl font-bold">{fm(m.emptyTitle)}</h2>
            <p className="mt-2 max-w-2xl text-web-text-muted">{fm(m.emptyBody)}</p>
            <ButtonLink
              href={webPath(segment, "/demo")}
              kind="secondary"
              cta="resources_empty_demo"
              className="mt-6"
            >
              {fm(m.openDemo)}
            </ButtonLink>
          </div>
        ) : (
          <ul className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
            {posts.map((post) => (
              <li key={post.slug}>
                <article
                  aria-labelledby={`post-${post.slug}`}
                  className="flex h-full flex-col rounded-web-card border border-web-rule p-6"
                >
                  <h2 id={`post-${post.slug}`} className="text-xl font-bold">
                    <Link
                      href={`${here}/${post.slug}`}
                      className="hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
                    >
                      {post.title}
                    </Link>
                  </h2>
                  {post.published_at ? (
                    <p className="mt-2 text-sm text-web-text-muted">
                      {fm(m.published, {
                        date: longDate(post.published_at, WEB_LOCALES[segment]),
                      })}
                    </p>
                  ) : null}
                  {post.excerpt ? <p className="mt-3 text-web-text-muted">{post.excerpt}</p> : null}
                </article>
              </li>
            ))}
          </ul>
        )}
        {list && list.pages > 1 ? (
          <nav aria-label={fm(m.pagination)} className="mt-10 flex items-center gap-6">
            {pageNo > 1 ? (
              <Link
                href={pageNo === 2 ? here : `${here}?page=${pageNo - 1}`}
                className="font-semibold text-web-link underline"
              >
                {fm(m.newer)}
              </Link>
            ) : null}
            <span className="text-web-text-muted">
              {fm(m.pageOf, { page: pageNo, pages: list.pages })}
            </span>
            {pageNo < list.pages ? (
              <Link
                href={`${here}?page=${pageNo + 1}`}
                className="font-semibold text-web-link underline"
              >
                {fm(m.older)}
              </Link>
            ) : null}
          </nav>
        ) : null}
      </Section>
      <Section surface="mist" labelledBy="resources-newsletter" testId="resources-newsletter">
        <div className="max-w-xl rounded-web-card bg-web-paper p-6 md:p-8">
          <LeadForm
            type="newsletter"
            locale={segment}
            captcha={captchaConfig()}
            headingId="resources-newsletter"
          />
        </div>
      </Section>
    </main>
  );
}
