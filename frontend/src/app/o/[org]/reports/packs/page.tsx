import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PacksHome } from "@/reports/packs/PacksHome";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Reports → Management packs (K-06-T09), `/o/:org/reports/packs`. */
export default async function PacksPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      <PacksHome org={org} />
    </AppShell>
  );
}
