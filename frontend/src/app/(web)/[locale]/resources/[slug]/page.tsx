import "@/web/content/register";

import { RichTextBlock } from "@numo9/ui/server-safe";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import type { FormatMessage } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { contentSource, type CmsPost } from "@/web/content";
import { isWebSegment, webPath, WEB_LOCALES, type WebSegment } from "@/web/locale";
import { longDate } from "@/web/resources/date";
import { resourcesMessages as m } from "@/web/resources/messages";
import { ButtonLink, CtaBand, Section } from "@/web/ui";
import { EnglishOnly } from "@/web/content/EnglishOnly";
import { alternatesFor, articlePaths, englishOnlyAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { article, breadcrumbList } from "@/web/seo/jsonld";

interface Params {
  params: Promise<{ locale: string; slug: string }>;
}

/** Any article address may exist (articles are published without a deploy). */
export const dynamicParams = true;

function byline(post: CmsPost, fm: FormatMessage, locale: string): string | null {
  const date = post.published_at ? longDate(post.published_at, locale) : "";
  if (date && post.author_name) return fm(m.publishedBy, { date, author: post.author_name });
  if (date) return fm(m.published, { date });
  return post.author_name ? fm(m.byline, { author: post.author_name }) : null;
}

async function resolve(params: Params["params"]) {
  const { locale, slug } = await params;
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  const valid = /^[a-z0-9-]{1,120}$/.test(slug);
  const post = valid ? await contentSource().post(segment, slug) : null;
  // An English-only article at its French address: English with a notice (X-03).
  const english =
    valid && post === null && segment === "fr" ? await contentSource().post("en", slug) : null;
  return { segment, post, english };
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { segment, post, english } = await resolve(params);
  if (english !== null) {
    return {
      title: english.title,
      description: english.meta_description || undefined,
      alternates: englishOnlyAlternates(webPath("en", `/resources/${english.slug}`)),
      robots: { index: false, follow: true },
    };
  }
  if (post === null) return {};
  return {
    title: post.title,
    description: post.meta_description || undefined,
    alternates: alternatesFor(segment, articlePaths(segment, post)),
  };
}

/**
 * Article template (Q-01-T19): a published CMS blog article in the page's language — breadcrumb,
 * title, date and author, the sanitised body (the CMS's allow-list, applied on save), then the
 * trial band. Unknown or unpublished → the website 404.
 */
export default async function ArticlePage({ params }: Params) {
  const [{ segment, post, english }, fm] = await Promise.all([resolve(params), getFormatMessage()]);
  if (english !== null) {
    const englishHref = webPath("en", `/resources/${english.slug}`);
    return (
      <main id="main" tabIndex={-1} className="outline-none" data-source="english-only">
        <EnglishOnly fm={fm} englishHref={englishHref}>
          <article aria-labelledby="article-title" data-testid="article">
            <Section>
              <h1
                id="article-title"
                className="max-w-4xl text-web-display-sm font-extrabold md:text-web-display-md"
              >
                {english.title}
              </h1>
            </Section>
            <RichTextBlock id="article-body" html={english.body} />
          </article>
        </EnglishOnly>
      </main>
    );
  }
  if (post === null) notFound();
  const list = webPath(segment, "/resources");
  const path = webPath(segment, `/resources/${post.slug}`);
  const structured = [
    article({
      title: post.title,
      description: post.meta_description || post.excerpt || undefined,
      path,
      language: WEB_LOCALES[segment],
      publishedAt: post.published_at,
      author: post.author_name,
      image: post.cover?.url ?? null,
    }),
    breadcrumbList([
      { name: "Numo9", path: webPath(segment, "/") },
      { name: fm(m.title), path: list },
      { name: post.title, path },
    ]),
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={structured} />
      <article aria-labelledby="article-title" data-testid="article">
        <Section>
          <nav aria-label={fm(m.breadcrumb)}>
            <Link href={list} className="font-semibold text-web-link underline">
              {fm(m.backToList)}
            </Link>
          </nav>
          <h1
            id="article-title"
            className="mt-6 max-w-4xl text-web-display-sm font-extrabold md:text-web-display-md"
          >
            {post.title}
          </h1>
          <p className="mt-4 text-web-text-muted">{byline(post, fm, WEB_LOCALES[segment])}</p>
        </Section>
        <RichTextBlock id="article-body" html={post.body} />
      </article>
      <CtaBand
        id="article-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={webPath(segment, "/start/trial")} kind="inkOnSun" cta="article_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
