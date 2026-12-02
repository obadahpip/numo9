import { notFound } from "next/navigation";

import { DepreciationRuns } from "@/assets/depreciation/DepreciationRuns";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Depreciation runs (I-02-T12), `/o/:org/accounting/fixed-assets/depreciation-runs`. */
export default async function DepreciationRunsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets/depreciation-runs">
      <DepreciationRuns org={org} />
    </AppShell>
  );
}
