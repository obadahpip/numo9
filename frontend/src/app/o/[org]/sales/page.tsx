import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { SalesOverviewScreen } from "@/sales/overview/SalesOverviewScreen";

interface Params {
  org: string;
}

/** Sales overview (D-09-T07), `/o/:org/sales` — the shared OverviewPage (gap-22). */
export default async function SalesOverviewPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="sales">
      <SalesOverviewScreen org={org} />
    </AppShell>
  );
}
