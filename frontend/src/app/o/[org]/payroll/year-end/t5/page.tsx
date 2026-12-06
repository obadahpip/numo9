import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { T5WorksheetScreen } from "@/yearend/T5WorksheetScreen";

interface Params {
  org: string;
}

/** The T5 worksheet (N-08-T11), `/o/:org/payroll/year-end/t5`. */
export default async function T5WorksheetPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/year-end/t5">
      <T5WorksheetScreen org={org} />
    </AppShell>
  );
}
