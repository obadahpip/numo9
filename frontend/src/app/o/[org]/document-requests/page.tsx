import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { PortalRequestsList } from "@/practice-requests/PortalChecklist";
import { p } from "@/practice-requests/portalMessages";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(p.title)} · Numo9` };
}

/**
 * The organisation's document requests (O-03-T11), `/o/:org/document-requests`, beside the
 * Documents module until the O-05 portal shell embeds them (O-05-T13).
 */
export default async function PortalRequestsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="documents">
      <PortalRequestsList org={org} />
    </AppShell>
  );
}
