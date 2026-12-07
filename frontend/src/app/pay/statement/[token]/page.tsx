import type { Metadata } from "next";

import { AuthLayout } from "@/auth/AuthLayout";
import { defineMessages } from "@/i18n";
import { getFormatMessage } from "@/i18n/server";
import { PayPage } from "@/payments/pay/PayPage";

const m = defineMessages({
  title: {
    id: "payments.pay.statementPageTitle",
    defaultMessage: "Pay your statement",
    description: "Browser tab title of the statement pay page",
  },
});

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(m.title), referrer: "no-referrer", robots: { index: false } };
}

/**
 * `/pay/statement/<token>` (D-08-T07): the public pay page of a contact's statement link — the
 * open invoices oldest due first, one payment allocated oldest first; the same page as an invoice
 * link (P-02) on the statement API. No sign-in: the link token is the credential.
 */
export default async function PayStatementPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <AuthLayout wide>
      <PayPage token={decodeURIComponent(token)} scope="statement" />
    </AuthLayout>
  );
}
