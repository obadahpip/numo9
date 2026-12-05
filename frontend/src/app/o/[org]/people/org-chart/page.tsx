import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { OrgChartScreen } from "@/people/OrgChartScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Org chart (M-02-T10), `/o/:org/people/org-chart`. */
export default async function OrgChartPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/org-chart">
      <OrgChartScreen org={org} />
    </AppShell>
  );
}
