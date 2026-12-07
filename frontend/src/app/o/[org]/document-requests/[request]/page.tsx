import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { PortalChecklist } from "@/practice-requests/PortalChecklist";
import { p } from "@/practice-requests/portalMessages";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  request: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(p.title)} · Numo9` };
}

/** One request's checklist for the client (O-03-T11), `/o/:org/document-requests/:request`. */
export default async function PortalRequestPage({ params }: { params: Promise<Params> }) {
  const { org, request } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(request)) notFound();
  return (
    <AppShell org={org} modulePath="documents">
      <PortalChecklist org={org} requestId={request} />
    </AppShell>
  );
}
