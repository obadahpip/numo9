import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PayRunWizardScreen } from "@/payroll/runs/PayRunWizardScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/**
 * A pay run — wizard steps 4–5, approve and post (N-02-T18), `/o/:org/payroll/runs/:id`. The
 * shell's module stays Payroll settings (gated by payroll.core) until the pay-runs list
 * (N-02-T19) adds its own route.
 */
export default async function PayRunPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <PayRunWizardScreen org={org} id={id} />
    </AppShell>
  );
}
