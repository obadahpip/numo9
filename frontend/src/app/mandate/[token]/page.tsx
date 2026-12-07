import type { Metadata } from "next";

import { AuthLayout } from "@/auth/AuthLayout";
import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { MandatePage } from "@/payments/mandate/MandatePage";

const m = defineMessages({
  title: {
    id: "payments.mandate.pageTitle",
    defaultMessage: "Set up automatic payments",
    description: "Browser tab title",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(m.title), referrer: "no-referrer", robots: { index: false } };
}

/**
 * `/mandate/<token>` (P-04-T09): the public page where a customer authorizes pre-authorized debit
 * or saves a card for automatic payments — no sign-in, the random setup token is the credential;
 * `no-referrer` keeps it out of other sites' logs.
 */
export default async function MandateSetupPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <AuthLayout wide>
      <MandatePage token={decodeURIComponent(token)} />
    </AuthLayout>
  );
}
