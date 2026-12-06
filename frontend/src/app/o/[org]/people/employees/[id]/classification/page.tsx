import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ClassificationScreen } from "@/people/classification/ClassificationScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** Worker classification (N-11-T09 / T10), `/o/:org/people/employees/:id/classification`. */
export default async function ClassificationPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <ClassificationScreen org={org} workerId={id} />
    </AppShell>
  );
}
