import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { DemoLauncher } from "@/web/demo/DemoLauncher";
import { demoMessages as m } from "@/web/demo/messages";
import { WebIcon } from "@/web/icons";
import { captchaConfig } from "@/web/leads/captchaConfig";
import { LeadForm } from "@/web/leads/LeadForm";
import { isWebSegment, webPath, WEB_LOCALES } from "@/web/locale";
import { ProductPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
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
      <PageHero
        id="demo-hero"
        testId="demo-hero"
        tone="sun"
        title={fm(m.heroTitle)}
        lead={fm(m.heroLead)}
        aside={
          <Specimen tone="green">
            <ProductPaper code="accounting" fm={fm} locale={WEB_LOCALES[segment]} />
          </Specimen>
        }
      >
        <DemoLauncher />
      </PageHero>
      <Section labelledBy="demo-what">
        <SectionTitle id="demo-what">{fm(m.whatTitle)}</SectionTitle>
        <ul className="mt-8 grid gap-4 lg:grid-cols-3">
          {(
            [
              [m.what1, "green"],
              [m.what2, "violet"],
              [m.what3, "blue"],
            ] as const
          ).map(([item, tone]) => (
            <li
              key={item.id}
              data-tone={tone}
              className="flex gap-4 rounded-web-card bg-tone-tint p-6 text-lg leading-snug text-tone-ink"
            >
              <span className="grid size-9 shrink-0 place-items-center rounded-[9px] bg-tone-note">
                <WebIcon name="check" size={20} />
              </span>
              <span className="pt-1">{fm(item)}</span>
            </li>
          ))}
        </ul>
      </Section>
      <Section surface="wash" engraved labelledBy="demo-guided" testId="demo-guided">
        <div className="relative max-w-2xl rounded-web-card bg-web-paper p-6 md:p-10">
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
          <ButtonLink href={webPath(segment, "/start/trial")} cta="demo_band_trial">
            {fm(m.startTrial)}
          </ButtonLink>
        }
      />
    </main>
  );
}
