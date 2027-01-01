import { Rosette, type Tone } from "@numo9/ui/server-safe";
import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { accountantsMessages as m } from "@/web/accountants/messages";
import { WebIcon, type WebIconName } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { Faq } from "@/web/pricing/Faq";
import { ClientsPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { faqPage } from "@/web/seo/jsonld";
import { ButtonLink, CtaBand, PageHero, Section, SectionTitle, Specimen } from "@/web/ui";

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
    description: fm(m.heroLead),
    alternates: webAlternates(segment, "/accountants"),
  };
}

/**
 * For Accountants (Q-01-T14): the free practice account (decision 1), the workspace (directory,
 * client portal, practice tools, two books), how it works, FAQ; every CTA leads to the
 * accountant funnel (Q-01-T15) — never to a trial. Firms that want to talk first use the
 * partnership enquiry (Q-02-T07 lead form).
 */
export default async function AccountantsPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  const signup = webPath(segment, "/start/accountant");
  const features: { icon: WebIconName; tone: Tone; title: string; body: string }[] = [
    {
      icon: "practice",
      tone: "green",
      title: fm(m.directoryTitle),
      body: fm(m.directoryBody),
    },
    { icon: "portal", tone: "blue", title: fm(m.portalTitle), body: fm(m.portalBody) },
    { icon: "tax", tone: "violet", title: fm(m.practiceTitle), body: fm(m.practiceBody) },
    { icon: "books", tone: "gold", title: fm(m.booksTitle), body: fm(m.booksBody) },
  ];
  const faq = [
    { question: fm(m.faqFreeQ), answer: fm(m.faqFreeA) },
    { question: fm(m.faqWhoQ), answer: fm(m.faqWhoA) },
    { question: fm(m.faqMoveQ), answer: fm(m.faqMoveA) },
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={faqPage(faq, WEB_LOCALES[segment])} />
      <PageHero
        id="accountants-hero"
        testId="accountants-hero"
        tone="sun"
        title={fm(m.heroTitle)}
        lead={fm(m.heroLead)}
        aside={
          <Specimen tone="sun">
            <ClientsPaper fm={fm} locale={WEB_LOCALES[segment]} />
          </Specimen>
        }
      >
        <div className="flex flex-col gap-3 md:flex-row">
          <ButtonLink href={signup} cta="accountants_hero_signup">
            {fm(m.createPractice)}
          </ButtonLink>
          <ButtonLink href={webPath(segment, "/demo")} kind="secondary" cta="accountants_hero_demo">
            {fm(m.openDemo)}
          </ButtonLink>
        </div>
      </PageHero>
      <Section labelledBy="accountants-workspace" testId="accountants-workspace">
        <SectionTitle id="accountants-workspace">{fm(m.workspaceTitle)}</SectionTitle>
        <ul className="mt-10 grid gap-4 md:grid-cols-2">
          {features.map((f) => (
            <li key={f.title} className="flex">
              <div data-tone={f.tone} className="n9-note-link min-h-60 flex-1 p-7 md:p-8">
                <Rosette />
                <WebIcon name={f.icon} size={34} className="relative" />
                <h3 className="site-title relative mt-5 text-2xl">{f.title}</h3>
                <p className="relative mt-2 max-w-[44ch] text-lg leading-snug">{f.body}</p>
              </div>
            </li>
          ))}
        </ul>
      </Section>
      <Section surface="wash" labelledBy="accountants-how">
        <SectionTitle id="accountants-how">{fm(m.howTitle)}</SectionTitle>
        <ol className="mt-9 grid gap-4 md:grid-cols-3">
          {[m.step1, m.step2, m.step3].map((step, i) => (
            <li key={step.id} className="flex">
              <div className="n9-note-link min-h-64 flex-1 p-7">
                <Rosette />
                <span aria-hidden="true" className="figure relative block text-7xl leading-none">
                  {i + 1}
                </span>
                <p className="relative mt-auto pt-8 text-xl leading-snug">{fm(step)}</p>
              </div>
            </li>
          ))}
        </ol>
      </Section>
      <Section labelledBy="accountants-faq">
        <Faq id="accountants-faq" title={fm(m.faqTitle)} items={faq} />
      </Section>
      <Section
        surface="wash"
        engraved
        labelledBy="accountants-partner"
        testId="accountants-partner"
      >
        <div className="relative max-w-2xl rounded-web-card bg-web-paper p-6 md:p-10">
          <LeadForm
            type="partner"
            locale={segment}
            captcha={captchaConfig()}
            headingId="accountants-partner"
          />
        </div>
      </Section>
      <CtaBand
        id="accountants-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={signup} cta="accountants_band_signup">
            {fm(m.createPractice)}
          </ButtonLink>
        }
      />
    </main>
  );
}
