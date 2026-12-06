import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { YearEndHubScreen } from "@/yearend/YearEndHubScreen";

interface Params {
  org: string;
}

/** The year-end hub (N-08-T21), `/o/:org/payroll/year-end`. */
export default async function YearEndHubPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/year-end">
      <YearEndHubScreen org={org} />
    </AppShell>
  );
}
