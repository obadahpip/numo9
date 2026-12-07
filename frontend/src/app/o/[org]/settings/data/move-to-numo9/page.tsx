import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { MoveToNumo9Screen } from "@/xeroimport/MoveToNumo9Screen";

interface Params {
  org: string;
}

/** Settings → Data → Move to Numo9, the Xero importer (T-01-T25), `/o/:org/settings/data/move-to-numo9`. */
export default async function MoveToNumo9Page({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/data/move-to-numo9">
      <MoveToNumo9Screen org={org} />
    </AppShell>
  );
}
