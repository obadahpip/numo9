import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RoeListScreen } from "@/payroll/roe/RoeListScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Records of Employment — list, bulk ROE Web export, start an ROE (N-09-T09). */
export default async function RoeListPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/roe">
      <RoeListScreen org={org} />
    </AppShell>
  );
}
