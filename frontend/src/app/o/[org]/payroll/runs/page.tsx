import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PayRunList } from "@/payroll/runs/PayRunList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Pay runs (N-02-T19), `/o/:org/payroll/runs`: the list with status chips, filters and saved
 * views; New pay run / `Alt+P` opens the wizard. */
export default async function PayRunsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/runs">
      <PayRunList org={org} />
    </AppShell>
  );
}
