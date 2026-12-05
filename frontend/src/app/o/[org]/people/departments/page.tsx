import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DepartmentTree } from "@/people/DepartmentTree";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Departments & positions (M-02-T09), `/o/:org/people/departments`. */
export default async function DepartmentsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/departments">
      <DepartmentTree org={org} />
    </AppShell>
  );
}
