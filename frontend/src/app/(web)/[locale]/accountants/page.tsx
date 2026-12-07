import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { accountantsMessages as m } from "@/web/accountants/messages";
import { WebIcon, type WebIconName } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { Faq } from "@/web/pricing/Faq";
import { ButtonLink, CtaBand, Eyebrow, Section } from "@/web/ui";
import { webAlternates } from "@/web/seo/alternates";
import { JsonLd } from "@/web/seo/JsonLd";
import { faqPage } from "@/web/seo/jsonld";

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
  const features: { icon: WebIconName; title: string; body: string }[] = [
    { icon: "practice", title: fm(m.directoryTitle), body: fm(m.directoryBody) },
    { icon: "portal", title: fm(m.portalTitle), body: fm(m.portalBody) },
    { icon: "tax", title: fm(m.practiceTitle), body: fm(m.practiceBody) },
    { icon: "books", title: fm(m.booksTitle), body: fm(m.booksBody) },
  ];
  const faq = [
    { question: fm(m.faqFreeQ), answer: fm(m.faqFreeA) },
    { question: fm(m.faqWhoQ), answer: fm(m.faqWhoA) },
    { question: fm(m.faqMoveQ), answer: fm(m.faqMoveA) },
  ];
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <JsonLd data={faqPage(faq, WEB_LOCALES[segment])} />
      <Section surface="ink" labelledBy="accountants-hero" testId="accountants-hero">
        <Eyebrow onInk>{fm(m.eyebrow)}</Eyebrow>
        <h1
          id="accountants-hero"
          className="mt-4 max-w-4xl text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.heroTitle)}
        </h1>
        <p className="mt-6 max-w-2xl text-web-lead text-web-text-on-ink-muted">{fm(m.heroLead)}</p>
        <div className="mt-8 flex flex-col gap-3 md:flex-row">
          <ButtonLink href={signup} cta="accountants_hero_signup">
            {fm(m.createPractice)}
          </ButtonLink>
          <ButtonLink
            href={webPath(segment, "/demo")}
            kind="secondaryOnInk"
            cta="accountants_hero_demo"
          >
            {fm(m.openDemo)}
          </ButtonLink>
        </div>
      </Section>
      <Section labelledBy="accountants-workspace" testId="accountants-workspace">
        <h2
          id="accountants-workspace"
          className="text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {fm(m.workspaceTitle)}
        </h2>
        <ul className="mt-10 grid gap-5 md:grid-cols-2 lg:grid-cols-4">
          {features.map((f) => (
            <li key={f.title} className="rounded-web-card border border-web-rule p-6">
              <span className="inline-flex size-12 items-center justify-center rounded-xl bg-web-sun-soft">
                <WebIcon name={f.icon} />
              </span>
              <h3 className="mt-5 text-xl font-bold">{f.title}</h3>
              <p className="mt-2 text-web-text-muted">{f.body}</p>
            </li>
          ))}
        </ul>
      </Section>
      <Section surface="mist" labelledBy="accountants-how">
        <h2
          id="accountants-how"
          className="text-web-display-sm font-extrabold md:text-web-display-md"
        >
          {fm(m.howTitle)}
        </h2>
        <ol className="mt-8 grid gap-5 md:grid-cols-3">
          {[m.step1, m.step2, m.step3].map((step, i) => (
            <li key={step.id} className="flex gap-4 rounded-web-card bg-web-paper p-6">
              <span
                aria-hidden="true"
                className="inline-flex size-10 shrink-0 items-center justify-center rounded-full bg-web-sun font-extrabold text-web-text-on-sun"
              >
                {i + 1}
              </span>
              <p className="text-lg">{fm(step)}</p>
            </li>
          ))}
        </ol>
      </Section>
      <Section labelledBy="accountants-faq">
        <Faq id="accountants-faq" title={fm(m.faqTitle)} items={faq} />
      </Section>
      <Section surface="mist" labelledBy="accountants-partner" testId="accountants-partner">
        <div className="max-w-2xl rounded-web-card bg-web-paper p-6 md:p-8">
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
          <ButtonLink href={signup} kind="inkOnSun" cta="accountants_band_signup">
            {fm(m.createPractice)}
          </ButtonLink>
        }
      />
    </main>
  );
}
