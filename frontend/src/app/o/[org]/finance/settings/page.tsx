import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import {
  CreditTermsAccountsCard,
  FinanceSettingsHeading,
} from "@/finance/creditTerms/CreditTermsAccountsCard";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Finance settings with the credit terms accounts card (FN-04-T11), `/o/:org/finance/settings`. */
export default async function FinanceSettingsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="finance/settings">
      <div className="flex flex-col gap-6 p-6">
        <FinanceSettingsHeading />
        <CreditTermsAccountsCard org={org} />
      </div>
    </AppShell>
  );
}
