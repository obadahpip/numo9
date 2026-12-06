import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ClaimFormScreen } from "@/selfservice/ClaimsScreen";

interface Params {
  org: string;
  id: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** Self-service → edit your draft or rejected claim (M-06-T10). */
export default async function SelfServiceEditClaimPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <ClaimFormScreen org={org} id={id} />
    </AppShell>
  );
}
