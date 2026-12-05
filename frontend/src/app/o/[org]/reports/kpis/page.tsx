import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { KpiDashboard } from "@/kpis/KpiDashboard";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Management KPIs (H-13-T09), `/o/:org/reports/kpis`. */
export default async function KpiDashboardPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports/kpis">
      <KpiDashboard org={org} />
    </AppShell>
  );
}
