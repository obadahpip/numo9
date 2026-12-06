import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { SlipsScreen } from "@/selfservice/SlipsScreen";

interface Params {
  org: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** Self-service tax slips (M-06-T08), `/o/:org/me/slips` (`?slip=<id>` opens one). */
export default async function SelfServiceSlipsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ slip?: string }>;
}) {
  const { org } = await params;
  const { slip } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <SlipsScreen org={org} initialSlip={slip && ID.test(slip) ? slip : undefined} />
    </AppShell>
  );
}
