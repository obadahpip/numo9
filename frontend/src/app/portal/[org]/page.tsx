import { notFound, redirect } from "next/navigation";

import { portalHref } from "@/portal/nav";
import { ORG_SLUG } from "@/routing/routes";

/** `/portal/<org>` → the portal's home. */
export default async function PortalOrgRoot({ params }: { params: Promise<{ org: string }> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  redirect(portalHref(org));
}
