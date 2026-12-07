import "@/web/content/register";

import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { contactEmail, ContactFormSlot } from "@/web/company/ContactFormSlot";
import { companyMessages as m } from "@/web/company/messages";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { WebIcon, type WebIconName } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { isWebSegment, webPath, type WebSegment } from "@/web/locale";
import { Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";

async function load(params: Promise<{ locale: string }>) {
  const { locale } = await params;
  const segment: WebSegment = isWebSegment(locale) ? locale : "en";
  return { segment, page: await contentSource().page(segment, "contact") };
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  return {
    title: page?.meta_title || fm(m.contactTitle),
    description: page?.meta_description || fm(m.contactLead),
    alternates: webAlternates(segment, "/contact"),
  };
}

/**
 * Contact (Q-01-T19): heading, the CMS page `contact` (editable intro) when published, three
 * routes (demo, accountants, existing customers), and the contact form (Q-02-T07 lead form, with
 * the public address as an alternative when configured).
 */
export default async function ContactPage({ params }: { params: Promise<{ locale: string }> }) {
  const [{ segment, page }, fm] = await Promise.all([load(params), getFormatMessage()]);
  const routes: { icon: WebIconName; title: string; body: string; link: string; href: string }[] = [
    {
      icon: "demo",
      title: fm(m.demoTitle),
      body: fm(m.demoBody),
      link: fm(m.demoLink),
      href: webPath(segment, "/demo"),
    },
    {
      icon: "practice",
      title: fm(m.accountantsTitle),
      body: fm(m.accountantsBody),
      link: fm(m.accountantsLink),
      href: webPath(segment, "/accountants"),
    },
    {
      icon: "portal",
      title: fm(m.customersTitle),
      body: fm(m.customersBody),
      link: fm(m.customersLink),
      href: "/login",
    },
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none" data-source={page ? "cms" : "fallback"}>
      <Section surface="ink" labelledBy="contact-heading" testId="contact-hero">
        <h1
          id="contact-heading"
          className="max-w-4xl text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.contactTitle)}
        </h1>
        {page ? null : (
          <p className="mt-6 max-w-2xl text-web-lead text-web-text-on-ink-muted">
            {fm(m.contactLead)}
          </p>
        )}
      </Section>
      {page ? <CmsSections page={page} fm={fm} path={webPath(segment, "/contact")} /> : null}
      <Section surface="mist" labelledBy="contact-ways" testId="contact-ways">
        <h2 id="contact-ways" className="text-web-display-sm font-extrabold">
          {fm(m.waysTitle)}
        </h2>
        <ul className="mt-8 grid gap-5 md:grid-cols-3">
          {routes.map((r) => (
            <li key={r.href} className="flex flex-col rounded-web-card bg-web-paper p-6">
              <span className="inline-flex size-12 items-center justify-center rounded-xl bg-web-sun-soft">
                <WebIcon name={r.icon} />
              </span>
              <h3 className="mt-5 text-xl font-bold">{r.title}</h3>
              <p className="mt-2 text-web-text-muted">{r.body}</p>
              <Link
                href={r.href}
                className="mt-auto pt-5 font-semibold text-web-link underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-web-focus"
              >
                {r.link}
              </Link>
            </li>
          ))}
        </ul>
      </Section>
      <Section labelledBy="contact-form" testId="contact-form">
        <h2 id="contact-form" className="text-web-display-sm font-extrabold">
          {fm(m.formTitle)}
        </h2>
        <div className="mt-6 max-w-3xl">
          <ContactFormSlot
            fm={fm}
            email={contactEmail()}
            locale={segment}
            captcha={captchaConfig()}
          />
        </div>
      </Section>
    </main>
  );
}
