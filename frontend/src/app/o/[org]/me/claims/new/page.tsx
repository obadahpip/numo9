import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ClaimFormScreen } from "@/selfservice/ClaimsScreen";

interface Params {
  org: string;
}

/** Self-service → new expense claim (M-06-T10): the E-04 form, you are the claimant. */
export default async function SelfServiceNewClaimPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <ClaimFormScreen org={org} />
    </AppShell>
  );
}
