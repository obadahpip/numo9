import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RoeFormScreen } from "@/payroll/roe/RoeFormScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** One ROE — blocks with validation chips, ready / submit / amend, PDF and XML (N-09-T09). */
export default async function RoePage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/roe">
      <RoeFormScreen org={org} id={id} />
    </AppShell>
  );
}
