import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { NewPayRunScreen } from "@/payroll/runs/NewPayRunScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** New pay run — wizard step 1 before the run exists (N-02-T15), `/o/:org/payroll/runs/new`
 * (`Alt+P`, N-02-T19); `?schedule=&period_start=` pre-select the period (N-10-T06). */
export default async function NewPayRunPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const query = await searchParams;
  // N-10-T06: the practice payroll page pre-selects the due schedule and period.
  const text = (value: string | string[] | undefined) => (typeof value === "string" ? value : "");
  return (
    <AppShell org={org} modulePath="payroll/runs">
      <NewPayRunScreen
        org={org}
        initialSchedule={text(query.schedule)}
        initialPeriodStart={text(query.period_start)}
      />
    </AppShell>
  );
}
