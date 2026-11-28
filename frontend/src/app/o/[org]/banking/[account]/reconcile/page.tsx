import { notFound } from "next/navigation";

import { ReconcileScreen } from "@/banking/reconcile/ReconcileScreen";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  account: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Reconcile a bank account, two panes (F-05-T12), `/o/:org/banking/:account/reconcile`. */
export default async function ReconcilePage({ params }: { params: Promise<Params> }) {
  const { org, account } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(account)) notFound();
  return (
    <AppShell org={org} modulePath="banking">
      <ReconcileScreen org={org} account={account} />
    </AppShell>
  );
}
