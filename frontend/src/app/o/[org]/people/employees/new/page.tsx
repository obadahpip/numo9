import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AddWorkerWizardScreen } from "@/people/AddWorkerWizardScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Add-employee wizard (M-01-T14), `/o/:org/people/employees/new[?resume=<id>]`. */
export default async function NewEmployeePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ resume?: string }>;
}) {
  const { org } = await params;
  const { resume } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <AddWorkerWizardScreen org={org} resumeId={resume} />
    </AppShell>
  );
}
