import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RemittancesScreen } from "@/payroll/remittances/RemittancesScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Remittances — calendar and list (N-07-T13), `/o/:org/payroll/remittances`. */
export default async function RemittancesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/remittances">
      <RemittancesScreen org={org} />
    </AppShell>
  );
}
