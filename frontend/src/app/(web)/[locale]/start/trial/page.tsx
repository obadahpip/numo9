import type { Metadata } from "next";

import { getFormatMessage } from "@/i18n/server";
import { loadCatalogue } from "@/web/catalogue/load";
import { FunnelShell } from "@/web/funnel/FunnelShell";
import { trialMessages as t } from "@/web/funnel/trialMessages";
import { TrialFunnel } from "@/web/funnel/trialSteps";
import { isWebSegment, WEB_LOCALES } from "@/web/locale";
import { ProductPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { Specimen } from "@/web/ui";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return {
    title: fm(t.pageTitle),
    robots: { index: false },
    alternates: webAlternates(segment, "/start/trial"),
  };
}

const one = (value: string | string[] | undefined) =>
  (Array.isArray(value) ? value[0] : value) ?? "";

/**
 * Organisation trial funnel (Q-01-T16): `?package=<code>&interval=month|year` from the pricing page
 * pre-selects step 3; `&intent=subscribe` ("Subscribe now", Q-01-T17) leads to Stripe Checkout
 * after the first sign-in. Packages come from the live catalogue (or its snapshot).
 */
export default async function TrialSignupPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [{ locale }, query] = await Promise.all([params, searchParams]);
  const segment = isWebSegment(locale) ? locale : "en";
  const [{ catalogue }, fm] = await Promise.all([loadCatalogue(segment), getFormatMessage()]);
  const interval = one(query.interval) === "year" ? "year" : "month";
  return (
    <FunnelShell
      aside={
        <Specimen tone="green">
          <ProductPaper code="accounting" fm={fm} locale={WEB_LOCALES[segment]} />
        </Specimen>
      }
    >
      <TrialFunnel
        packages={catalogue.packages}
        locale={WEB_LOCALES[segment]}
        initialPackage={one(query.package)}
        initialInterval={interval}
        subscribe={one(query.intent) === "subscribe"}
      />
    </FunnelShell>
  );
}
