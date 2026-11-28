import { notFound } from "next/navigation";

import { ReconciliationReportScreen } from "@/banking/reconcile/ReconciliationReport";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  account: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Reconciliation report (F-05-T14), `/o/:org/banking/:account/reconcile/report`. */
export default async function ReconciliationReportPage({ params }: { params: Promise<Params> }) {
  const { org, account } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(account)) notFound();
  return (
    <AppShell org={org} modulePath="banking">
      <ReconciliationReportScreen org={org} account={account} />
    </AppShell>
  );
}
