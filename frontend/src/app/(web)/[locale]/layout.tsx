import type { Metadata } from "next";
import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { webFont } from "@/web/fonts";
import { SiteFooter } from "@/web/layout/SiteFooter";
import { SiteHeader } from "@/web/layout/SiteHeader";
import { analyticsDomain, analyticsEndpoint } from "@/web/analyticsConfig";
import { FirstTouch } from "@/web/layout/FirstTouch";
import { LanguageSuggestion } from "@/web/layout/LanguageSuggestion";
import { WebAnalytics } from "@/web/layout/WebAnalytics";
import { isWebSegment, WEB_SEGMENTS } from "@/web/locale";
import { indexable, siteUrl, verification } from "@/web/seo/site";

const messages = defineMessages({
  titleTemplate: {
    id: "web.meta.titleTemplate",
    defaultMessage: "{page} · Numo9",
    description: "Browser tab title of a website page; {page} is the page's own title",
  },
  title: {
    id: "web.meta.title",
    defaultMessage: "Numo9 — Canadian books, taxes and payroll",
    description: "Default browser tab title of the public website",
  },
  description: {
    id: "web.meta.description",
    defaultMessage:
      "Accounting, GST/HST and QST, payroll, inventory and finance for Canadian businesses. Free for accountants.",
    description: "Default meta description of the public website",
  },
});

/**
 * Public website (Q-01-T05): the `(web)` route group of the Next.js app, under a language prefix
 * — `/en/…` and `/fr/…` (src/web/locale.ts). Only those two prefixes exist (`dynamicParams =
 * false`): anything else is a 404. Pages render on the server for every request (the root layout
 * reads the locale and the CSP nonce per request); live data — prices, the founding counter — is
 * fetched with a 60-second revalidation (ISR data cache, Q-01-T06/T07). Security headers come from
 * next.config.ts like every route.
 */
export const dynamicParams = false;
export const revalidate = 60;

export function generateStaticParams() {
  return WEB_SEGMENTS.map((locale) => ({ locale }));
}

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  const index = indexable();
  return {
    // Absolute URLs of canonical / hreflang / Open Graph tags (Q-04-T05).
    metadataBase: new URL(siteUrl()),
    title: {
      default: fm(messages.title),
      template: fm(messages.titleTemplate, { page: "%s" }),
    },
    description: fm(messages.description),
    // Only production may be indexed (Q-04-T04); staging and development say noindex too.
    robots: { index, follow: index },
    // Search Console / Bing ownership meta tags, production only (Q-04-T10).
    verification: verification(),
  };
}

export default async function WebLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!isWebSegment(locale)) notFound();
  const fm = await getFormatMessage();
  return (
    <div
      data-site="web"
      className={`${webFont.className} flex min-h-screen flex-col bg-web-paper text-base text-web-text [overflow-wrap:anywhere]`}
    >
      {/* a suggestion in the browser's language, never a redirect (X-03-T09) */}
      <LanguageSuggestion segment={locale} />
      <SiteHeader segment={locale} />
      {children}
      <SiteFooter segment={locale} fm={fm} year={new Date().getFullYear()} />
      <FirstTouch />
      <WebAnalytics endpoint={analyticsEndpoint()} domain={analyticsDomain()} />
    </div>
  );
}
