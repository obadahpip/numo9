import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { CreditTermsScreen } from "@/finance/creditTerms/CreditTermsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Finance → Credit terms & interest (FN-04-T15), `/o/:org/finance/credit-terms`. */
export default async function CreditTermsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="finance/credit-terms">
      <div className="p-6">
        <CreditTermsScreen org={org} />
      </div>
    </AppShell>
  );
}
