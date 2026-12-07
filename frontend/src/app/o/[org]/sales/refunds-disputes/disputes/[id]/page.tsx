import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DisputeDetail } from "@/refunds-disputes/DisputeDetail";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One dispute (P-05-T08), `/o/:org/sales/refunds-disputes/disputes/:id`. */
export default async function DisputePage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org}>
      <DisputeDetail org={org} dispute={id} />
    </AppShell>
  );
}
