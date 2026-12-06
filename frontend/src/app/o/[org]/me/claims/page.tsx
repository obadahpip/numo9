import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ClaimsScreen } from "@/selfservice/ClaimsScreen";

interface Params {
  org: string;
}

/** Self-service expense claims (M-06-T10), `/o/:org/me/claims`: your claims only. */
export default async function SelfServiceClaimsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <ClaimsScreen org={org} />
    </AppShell>
  );
}
