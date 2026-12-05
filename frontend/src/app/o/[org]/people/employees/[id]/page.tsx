import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { WorkerProfileScreen } from "@/people/WorkerProfileScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** Employee profile (M-01-T12), `/o/:org/people/employees/:id` (`?tab=tax` opens a tab — the
 * pay-run pre-flight fix links, N-02-T15). */
export default async function EmployeePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ tab?: string }>;
}) {
  const { org, id } = await params;
  const { tab } = await searchParams;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <WorkerProfileScreen org={org} id={id} tab={tab} />
    </AppShell>
  );
}
