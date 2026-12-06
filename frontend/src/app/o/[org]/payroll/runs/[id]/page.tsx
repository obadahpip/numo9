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
 * A pay run — the wizard (`/o/:org/payroll/runs/:id`, `?step=1` … for a draft or calculated run):
 * period and pre-flight (N-02-T15), approve and post (N-02-T18). The shell's module stays Payroll
 * settings (gated by payroll.core) until the pay-runs list (N-02-T19) adds its own route.
 */
export default async function PayRunPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ step?: string; worker?: string }>;
}) {
  const { org, id } = await params;
  const { step, worker } = await searchParams;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <PayRunWizardScreen
        org={org}
        id={id}
        initialStep={Number(step) || undefined}
        focusWorker={worker}
      />
    </AppShell>
  );
}
