import type { Metadata } from "next";

import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { AccountantFunnel } from "@/web/funnel/accountantSteps";
import { FunnelShell } from "@/web/funnel/FunnelShell";
import { isWebSegment, WEB_LOCALES } from "@/web/locale";
import { ClientsPaper } from "@/web/samples/Papers";
import { webAlternates } from "@/web/seo/alternates";
import { Specimen } from "@/web/ui";

const messages = defineMessages({
  title: {
    id: "web.funnel.accountantPageTitle",
    defaultMessage: "Create your free accountant account",
    description: "Browser tab title of the accountant sign-up funnel",
  },
});

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return {
    title: fm(messages.title),
    robots: { index: false },
    alternates: webAlternates(segment, "/start/accountant"),
  };
}

/** Accountant sign-up funnel (Q-01-T15): account → practice + province → verify email. */
export default async function AccountantSignupPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  const fm = await getFormatMessage();
  return (
    <FunnelShell
      aside={
        <Specimen tone="sun">
          <ClientsPaper fm={fm} locale={WEB_LOCALES[segment]} />
        </Specimen>
      }
    >
      <AccountantFunnel locale={WEB_LOCALES[segment]} />
    </FunnelShell>
  );
}
