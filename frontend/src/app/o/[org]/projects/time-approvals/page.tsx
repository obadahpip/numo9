import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ApprovalInbox } from "@/timesheets/ApprovalInbox";

interface Params {
  org: string;
}

const UUID = /^[0-9a-f-]{36}$/i;
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** Time approval inbox (J-02-T10), `/o/:org/projects/time-approvals` (`?user=&week=`). */
export default async function TimeApprovalsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ user?: string; week?: string }>;
}) {
  const { org } = await params;
  const { user, week } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="projects/time-approvals">
      <ApprovalInbox
        org={org}
        user={user && UUID.test(user) ? user : undefined}
        week={week && DAY.test(week) ? week : undefined}
      />
    </AppShell>
  );
}
