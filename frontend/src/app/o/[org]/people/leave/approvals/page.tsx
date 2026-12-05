import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ApprovalInboxScreen } from "@/leave/ApprovalInboxScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Leave approval inbox (M-03-T13), `/o/:org/people/leave/approvals`. */
export default async function LeaveApprovalsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/leave/approvals">
      <ApprovalInboxScreen org={org} />
    </AppShell>
  );
}
