import type { Metadata } from "next";

import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { AccountantFunnel } from "@/web/funnel/accountantSteps";
import { FunnelShell } from "@/web/funnel/FunnelShell";
import { isWebSegment, WEB_LOCALES } from "@/web/locale";

const messages = defineMessages({
  title: {
    id: "web.funnel.accountantPageTitle",
    defaultMessage: "Create your free accountant account",
    description: "Browser tab title of the accountant sign-up funnel",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(messages.title), robots: { index: false } };
}

/** Accountant sign-up funnel (Q-01-T15): account → practice + province → verify email. */
export default async function AccountantSignupPage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  const segment = isWebSegment(locale) ? locale : "en";
  return (
    <FunnelShell>
      <AccountantFunnel locale={WEB_LOCALES[segment]} />
    </FunnelShell>
  );
}
