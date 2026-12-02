import { notFound } from "next/navigation";

import { ContinuityReport } from "@/assets/depreciation/ContinuityReport";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Fixed asset continuity (I-02-T13), `/o/:org/accounting/fixed-assets/continuity`. */
export default async function ContinuityPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets/continuity">
      <ContinuityReport org={org} />
    </AppShell>
  );
}
