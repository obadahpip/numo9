import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { SelfServiceHome } from "@/selfservice/SelfServiceHome";

interface Params {
  org: string;
}

/** Employee self-service home (M-06-T06), `/o/:org/me`: your pay, time off and documents. */
export default async function SelfServiceHomePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <SelfServiceHome org={org} />
    </AppShell>
  );
}
