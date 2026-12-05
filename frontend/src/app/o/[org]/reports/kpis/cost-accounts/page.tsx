import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { CostAccountsPage } from "@/kpis/CostAccountsPage";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Cost accounts for KPIs (H-13-T07), `/o/:org/reports/kpis/cost-accounts`. */
export default async function KpiCostAccountsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports/kpis/cost-accounts">
      <CostAccountsPage org={org} />
    </AppShell>
  );
}
