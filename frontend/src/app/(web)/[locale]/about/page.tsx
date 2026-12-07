import "@/web/content/register";

import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { companyMessages as m } from "@/web/company/messages";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { isWebSegment, webPath, type WebSegment } from "@/web/locale";
import { Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";

async function load(params: Promise<{ locale: string }>) {
  const { locale } = await params;
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  return { segment, page: await contentSource().page(segment, "about") };
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  return {
    title: page?.meta_title || fm(m.aboutTitle),
    description: page?.meta_description || fm(m.aboutLead),
    alternates: webAlternates(segment, "/about"),
  };
}

/**
 * About (Q-01-T19): the CMS page `about` in the page's language under the page's own h1 (its
 * first block is not a hero), or the catalogue's short About when the CMS has none.
 */
export default async function AboutPage({ params }: { params: Promise<{ locale: string }> }) {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  const startsWithHero = page?.blocks[0]?.type === "hero";
  return (
    <main id="main" tabIndex={-1} className="outline-none" data-source={page ? "cms" : "fallback"}>
      {startsWithHero ? null : (
        <Section surface="ink" labelledBy="about-heading" testId="about-hero">
          <h1
            id="about-heading"
            className="max-w-4xl text-web-display-sm font-extrabold md:text-web-display-lg"
          >
            {page?.title ?? fm(m.aboutTitle)}
          </h1>
          {page ? null : (
            <p className="mt-6 max-w-2xl text-web-lead text-web-text-on-ink-muted">
              {fm(m.aboutLead)}
            </p>
          )}
        </Section>
      )}
      {page ? <CmsSections page={page} fm={fm} path={webPath(segment, "/about")} /> : null}
    </main>
  );
}
