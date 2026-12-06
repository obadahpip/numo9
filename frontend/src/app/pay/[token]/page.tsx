import type { Metadata } from "next";

import { AuthLayout } from "@/auth/AuthLayout";
import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { PayPage } from "@/payments/pay/PayPage";

const m = defineMessages({
  title: {
    id: "payments.pay.pageTitle",
    defaultMessage: "Pay invoice",
    description: "Browser tab title",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(m.title), referrer: "no-referrer", robots: { index: false } };
}

/**
 * `/pay/<token>` (P-02-T12): the public invoice pay page — no sign-in, the random link token is the
 * credential; `no-referrer` keeps it out of other sites' logs. `?updated=1` comes from the revision
 * redirect (`/pay/<token>/r/<n>`) after the invoice was revised during checkout.
 */
export default async function PayInvoicePage({
  params,
  searchParams,
}: {
  params: Promise<{ token: string }>;
  searchParams: Promise<{ updated?: string }>;
}) {
  const { token } = await params;
  const { updated } = await searchParams;
  return (
    <AuthLayout wide>
      <PayPage token={decodeURIComponent(token)} updated={updated === "1"} />
    </AuthLayout>
  );
}
