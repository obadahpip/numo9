import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { getFormatMessage } from "@/i18n/server";
import { cmsPath } from "@/website/cms/api";
import { CmsPageView } from "@/website/cms/CmsPageView";
import { loadCmsPage } from "@/website/cms/load";

interface Params {
  params: Promise<{ locale: string; slug: string }>;
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const { locale, slug } = await params;
  const page = await loadCmsPage(locale, slug);
  if (page === null) return {};
  return {
    title: page.meta_title,
    description: page.meta_description || undefined,
    robots: page.preview ? { index: false, follow: false } : undefined,
    alternates: {
      canonical: cmsPath(page.locale, page.slug),
      languages: Object.fromEntries(
        page.alternates.map((a) => [
          a.locale === "fr-ca" ? "fr-CA" : "en-CA",
          cmsPath(a.locale, a.slug),
        ]),
      ),
    },
  };
}

/**
 * `/cms/<locale>/<slug>` (Q-03): a CMS page rendered from the public content API with ISR (60 s
 * and on-demand revalidation, Q-03-T09). The website pages of Q-01 can use the same loader and
 * view under their own routes.
 */
export default async function CmsRoutePage({ params }: Params) {
  const { locale, slug } = await params;
  const page = await loadCmsPage(locale, slug);
  if (page === null) notFound();
  const fm = await getFormatMessage();
  return <CmsPageView page={page} fm={fm} path={cmsPath(page.locale, page.slug)} />;
}
