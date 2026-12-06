import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PolicyLibrary } from "@/hrdocs/PolicyLibrary";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

interface Search {
  policy?: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** HR policy library (M-05-T09), `/o/:org/people/policies` (`?policy=` opens one). */
export default async function PoliciesPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Search>;
}) {
  const { org } = await params;
  const { policy } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/policies">
      <PolicyLibrary org={org} initial={policy && UUID.test(policy) ? policy : null} />
    </AppShell>
  );
}
