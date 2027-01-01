import "@/web/content/register";

import { PRODUCT_TONES, Rosette } from "@numo9/ui/server-safe";
import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { contentSource } from "@/web/content";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { resourcesMessages as m } from "@/web/resources/messages";
import { longDate } from "@/web/resources/date";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { webAlternates } from "@/web/seo/alternates";
import { ButtonLink, PageHero, Section } from "@/web/ui";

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
      <PageHero id="resources-heading" tone="sun" title={fm(m.title)} lead={fm(m.lead)} />
      <Section testId="resources-list">
        {posts.length === 0 ? (
          <div
            data-testid="resources-empty"
            data-tone="sun"
            className="relative overflow-clip rounded-web-card bg-tone-tint p-8 md:p-12"
          >
            <Rosette className="-end-24 -bottom-48 size-[32rem]" />
            <h2 className="site-title relative text-3xl">{fm(m.emptyTitle)}</h2>
            <p className="relative mt-3 max-w-2xl text-lg">{fm(m.emptyBody)}</p>
            <ButtonLink
              href={webPath(segment, "/demo")}
              cta="resources_empty_demo"
              className="relative mt-7"
            >
              {fm(m.openDemo)}
            </ButtonLink>
          </div>
        ) : (
          <ul className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {posts.map((post, index) => (
              <li key={post.slug} className="flex">
                <article
                  aria-labelledby={`post-${post.slug}`}
                  data-tone={Object.values(PRODUCT_TONES)[index % 5]}
                  className="n9-note-link min-h-72 flex-1 p-7"
                >
                  <Rosette />
                  <h2 id={`post-${post.slug}`} className="site-title relative text-2xl">
                    {/* The whole note is the target. */}
                    <Link
                      href={`${here}/${post.slug}`}
                      className="after:absolute after:-inset-7 hover:underline"
                    >
                      {post.title}
                    </Link>
                  </h2>
                  {post.excerpt ? (
                    <p className="relative mt-3 mb-6 text-lg leading-snug">{post.excerpt}</p>
                  ) : null}
                  {post.published_at ? (
                    <p className="relative mt-auto">
                      {fm(m.published, {
                        date: longDate(post.published_at, WEB_LOCALES[segment]),
                      })}
                    </p>
                  ) : null}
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
                className="inline-flex min-h-11 items-center font-semibold underline"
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
                className="inline-flex min-h-11 items-center font-semibold underline"
              >
                {fm(m.older)}
              </Link>
            ) : null}
          </nav>
        ) : null}
      </Section>
      <Section
        surface="wash"
        engraved
        labelledBy="resources-newsletter"
        testId="resources-newsletter"
      >
        <div className="relative max-w-2xl rounded-web-card bg-web-paper p-6 md:p-10">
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
