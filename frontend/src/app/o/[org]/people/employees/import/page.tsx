import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { WorkerImport } from "@/people/WorkerImport";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Worker import (M-01-T15), `/o/:org/people/employees/import`. */
export default async function ImportWorkersPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <WorkerImport org={org} />
    </AppShell>
  );
}
