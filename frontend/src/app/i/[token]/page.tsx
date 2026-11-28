import type { Metadata } from "next";

import { AuthLayout } from "@/auth/AuthLayout";
import { getFormatMessage } from "@/i18n/server";
import { PublicInvoice } from "@/sales/invoices/revisions/PublicInvoice";
import { pim } from "@/sales/invoices/revisions/publicMessages";

export async function generateMetadata(): Promise<Metadata> {
  const fm = await getFormatMessage();
  return { title: fm(pim.pageTitle), referrer: "no-referrer", robots: { index: false } };
}

/**
 * `/i/<token>` (D-03b-T23): where an invoice email's "View invoice" link lands once the invoice
 * was revised — the current revision, with "This invoice was revised". No sign-in: the signed
 * token is the credential; `no-referrer` keeps it out of other sites' logs.
 */
export default async function PublicInvoicePage({
  params,
}: {
  params: Promise<{ token: string }>;
}) {
  const { token } = await params;
  return (
    <AuthLayout wide>
      <PublicInvoice token={decodeURIComponent(token)} />
    </AuthLayout>
  );
}
