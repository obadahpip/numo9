import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PayStubsScreen } from "@/payroll/stubs/PayStubsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** A run's pay stubs and the stub viewer (N-05-T09), `/o/:org/payroll/runs/:id/stubs`. */
export default async function PayStubsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ stub?: string }>;
}) {
  const { org, id } = await params;
  const { stub } = await searchParams;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/runs">
      <PayStubsScreen org={org} runId={id} initialStub={stub && ID.test(stub) ? stub : undefined} />
    </AppShell>
  );
}
