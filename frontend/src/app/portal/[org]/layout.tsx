import { notFound } from "next/navigation";
import type { ReactNode } from "react";

import { PortalFrame } from "@/portal/PortalFrame";
import { ORG_SLUG } from "@/routing/routes";

/**
 * The client portal's route group (O-05-T02): `/portal/<org>/…` inside the portal shell, whose
 * guard renders the not-found state for anyone without portal access to the organisation.
 */
export default async function PortalLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ org: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return <PortalFrame org={org}>{children}</PortalFrame>;
}
