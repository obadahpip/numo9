import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { DemoLauncher } from "@/web/demo/DemoLauncher";
import { demoMessages as m } from "@/web/demo/messages";
import { WebIcon } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { isWebSegment, webPath } from "@/web/locale";
import { ButtonLink, CtaBand, Eyebrow, Section } from "@/web/ui";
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
    description: fm(m.heroLead),
    alternates: webAlternates(segment, "/demo"),
  };
}

/**
 * Demo page (Q-01-T18): open an instant demo organisation (U-07) with a progress state; or book a
 * guided demo with a person (Q-02-T07 lead form, preferred time).
 */
export default async function DemoPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return (
    <main id="main" tabIndex={-1} className="outline-none">
      <Section surface="ink" labelledBy="demo-hero" testId="demo-hero">
        <Eyebrow onInk>{fm(m.eyebrow)}</Eyebrow>
        <h1
          id="demo-hero"
          className="mt-4 max-w-3xl text-web-display-sm font-extrabold md:text-web-display-lg"
        >
          {fm(m.heroTitle)}
        </h1>
        <p className="mt-6 mb-8 max-w-2xl text-web-lead text-web-text-on-ink-muted">
          {fm(m.heroLead)}
        </p>
        <DemoLauncher />
      </Section>
      <Section labelledBy="demo-what">
        <h2 id="demo-what" className="text-web-display-sm font-extrabold md:text-web-display-md">
          {fm(m.whatTitle)}
        </h2>
        <ul className="mt-8 grid gap-4 md:grid-cols-3">
          {[m.what1, m.what2, m.what3].map((item) => (
            <li key={item.id} className="flex gap-3 rounded-web-card border border-web-rule p-6">
              <WebIcon name="check" className="shrink-0" />
              <span>{fm(item)}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section surface="mist" labelledBy="demo-guided" testId="demo-guided">
        <div className="max-w-2xl rounded-web-card bg-web-paper p-6 md:p-8">
          <LeadForm
            type="demo"
            locale={segment}
            captcha={captchaConfig()}
            headingId="demo-guided"
          />
        </div>
      </Section>
      <CtaBand
        id="demo-cta"
        title={fm(m.ctaTitle)}
        body={fm(m.ctaBody)}
        action={
          <ButtonLink href={webPath(segment, "/start/trial")} kind="inkOnSun" cta="demo_band_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
