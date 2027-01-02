import "@/web/content/register";

import { Rosette, type Tone } from "@numo9/ui/server-safe";
import type { Metadata } from "next";
import Link from "next/link";

import { getFormatMessage } from "@/i18n/server";
import { contactEmail } from "@/web/company/contactEmail";
import { ContactFormSlot } from "@/web/company/ContactFormSlot";
import { companyMessages as m } from "@/web/company/messages";
import { contentSource } from "@/web/content";
import { CmsSections } from "@/web/content/CmsSections";
import { WebIcon, type WebIconName } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { isWebSegment, webPath, type WebSegment } from "@/web/locale";
import { webAlternates } from "@/web/seo/alternates";
import { PageHero, Section, SectionTitle } from "@/web/ui";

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
  const routes: {
    icon: WebIconName;
    tone: Tone;
    title: string;
    body: string;
    link: string;
    href: string;
  }[] = [
    {
      icon: "demo",
      tone: "sun",
      title: fm(m.demoTitle),
      body: fm(m.demoBody),
      link: fm(m.demoLink),
      href: webPath(segment, "/demo"),
    },
    {
      icon: "practice",
      tone: "green",
      title: fm(m.accountantsTitle),
      body: fm(m.accountantsBody),
      link: fm(m.accountantsLink),
      href: webPath(segment, "/accountants"),
    },
    {
      icon: "portal",
      tone: "blue",
      title: fm(m.customersTitle),
      body: fm(m.customersBody),
      link: fm(m.customersLink),
      href: "/login",
    },
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none" data-source={page ? "cms" : "fallback"}>
      <PageHero
        id="contact-heading"
        testId="contact-hero"
        tone="sun"
        title={fm(m.contactTitle)}
        lead={page ? null : fm(m.contactLead)}
      />
      {page ? <CmsSections page={page} fm={fm} path={webPath(segment, "/contact")} /> : null}
      <Section labelledBy="contact-ways" testId="contact-ways">
        <SectionTitle id="contact-ways">{fm(m.waysTitle)}</SectionTitle>
        <ul className="mt-8 grid gap-4 md:grid-cols-3">
          {routes.map((r) => (
            <li key={r.href} className="flex">
              <div data-tone={r.tone} className="n9-note-link min-h-64 flex-1 p-7">
                <Rosette />
                <WebIcon name={r.icon} size={34} className="relative" />
                <h3 className="site-title relative mt-4 text-2xl">{r.title}</h3>
                <p className="relative mt-2 mb-6 text-lg leading-snug">{r.body}</p>
                <Link href={r.href} className="n9-note-more relative mt-auto hover:bg-web-paper">
                  {r.link}
                </Link>
              </div>
            </li>
          ))}
        </ul>
      </Section>
      <Section surface="wash" engraved labelledBy="contact-form" testId="contact-form">
        {/* The form shows the same words as its own title. */}
        <h2 id="contact-form" className="sr-only">
          {fm(m.formTitle)}
        </h2>
        <div className="relative max-w-2xl">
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
