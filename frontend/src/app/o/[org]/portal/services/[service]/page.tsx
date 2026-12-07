import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ServiceDetail } from "@/portal-services/ServiceDetail";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  service: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One service in the portal (P-03-T09), `/o/:org/portal/services/:service`; Stripe Checkout's
 * cancel URL returns here with `?checkout=cancelled`. */
export default async function PortalServicePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ checkout?: string }>;
}) {
  const { org, service } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(service)) notFound();
  const { checkout } = await searchParams;
  return (
    <AppShell org={org}>
      <ServiceDetail org={org} service={service} cancelled={checkout === "cancelled"} />
    </AppShell>
  );
}
