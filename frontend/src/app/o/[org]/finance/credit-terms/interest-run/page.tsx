import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { InterestRunScreen } from "@/finance/creditTerms/InterestRunScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Finance → Credit terms & interest → Interest run (FN-04-T15), `…/credit-terms/interest-run`. */
export default async function InterestRunPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="finance/credit-terms">
      <div className="p-6">
        <InterestRunScreen org={org} />
      </div>
    </AppShell>
  );
}
