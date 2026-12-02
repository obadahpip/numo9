import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TraceScreen } from "@/inventory/TraceScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Traceability of batches and serial numbers (H-06-T12), `/o/:org/inventory/trace?batch=` or
 * `?serial=`. */
export default async function TracePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { org } = await params;
  const { batch, serial } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  const id = (value: unknown) => (typeof value === "string" && ID.test(value) ? value : "");
  return (
    <AppShell org={org} modulePath="inventory/trace">
      <TraceScreen org={org} batch={id(batch)} serial={id(serial)} />
    </AppShell>
  );
}
