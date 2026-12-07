import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ShopScreen } from "@/portal-services/ShopScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** The portal's services shop (P-03-T09), `/o/:org/portal/services`. */
export default async function PortalServicesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <ShopScreen org={org} />
    </AppShell>
  );
}
