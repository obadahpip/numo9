import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { LeaveScreen } from "@/selfservice/LeaveScreen";

interface Params {
  org: string;
}

/** Self-service time off (M-06-T09), `/o/:org/me/leave`: your balances and requests. */
export default async function SelfServiceLeavePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <LeaveScreen org={org} />
    </AppShell>
  );
}
