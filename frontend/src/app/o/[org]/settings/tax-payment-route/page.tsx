import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";
import { TaxPaymentRouteScreen } from "@/tax/payments/route/TaxPaymentRouteScreen";

interface Params {
  org: string;
}

/** Settings → Tax payment route (P-06-T15), `/o/:org/settings/tax-payment-route`. */
export default async function TaxPaymentRoutePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/tax-payment-route">
      <SettingsLayout org={org} section="settings/tax-payment-route">
        <TaxPaymentRouteScreen org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
