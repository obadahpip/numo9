import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { WorkerList } from "@/people/WorkerList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Employees (M-01-T11), `/o/:org/people/employees`. */
export default async function EmployeesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <WorkerList org={org} />
    </AppShell>
  );
}
