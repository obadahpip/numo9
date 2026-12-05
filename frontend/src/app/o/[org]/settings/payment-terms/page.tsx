import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PaymentTermsScreen } from "@/finance/creditTerms/PaymentTermsScreen";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Payment terms with the term editor (FN-04-T13), `/o/:org/settings/payment-terms`. */
export default async function PaymentTermsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/payment-terms">
      <SettingsLayout org={org} section="settings/payment-terms">
        <PaymentTermsScreen org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
