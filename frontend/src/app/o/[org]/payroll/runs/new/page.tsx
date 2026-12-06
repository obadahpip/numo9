import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { NewPayRunScreen } from "@/payroll/runs/NewPayRunScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** New pay run — wizard step 1 before the run exists (N-02-T15), `/o/:org/payroll/runs/new`
 * (`Alt+P`, N-02-T19). */
export default async function NewPayRunPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/runs">
      <NewPayRunScreen org={org} />
    </AppShell>
  );
}
