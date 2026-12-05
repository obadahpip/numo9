import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PackBuilder } from "@/reports/packs/PackBuilder";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  pack: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Reports → Management packs → one pack (K-06-T09), `/o/:org/reports/packs/:pack`: the builder. */
export default async function PackPage({ params }: { params: Promise<Params> }) {
  const { org, pack } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(pack)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      <PackBuilder org={org} pack={pack} />
    </AppShell>
  );
}
