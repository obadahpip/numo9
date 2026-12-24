import { notFound, redirect } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RoeNewScreen } from "@/payroll/roe/RoeNewScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** New ROE for `?worker=<id>` — prefilled blocks (N-09-T09); the offboarding task `roe` links
 * here. */
export default async function NewRoePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ worker?: string }>;
}) {
  const { org } = await params;
  const { worker } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  // Opened without an employee: the ROE list is where one is chosen.
  if (!worker || !ID.test(worker)) redirect(`/o/${org}/payroll/roe`);
  return (
    <AppShell org={org} modulePath="payroll/roe">
      <RoeNewScreen org={org} worker={worker && ID.test(worker) ? worker : ""} />
    </AppShell>
  );
}
