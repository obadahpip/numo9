import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { PayStubsScreen } from "@/selfservice/PayScreen";

interface Params {
  org: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** Self-service pay stubs (M-06-T07), `/o/:org/me/pay` (`?stub=<id>` opens one). */
export default async function SelfServicePayPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ stub?: string }>;
}) {
  const { org } = await params;
  const { stub } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <PayStubsScreen org={org} initialStub={stub && ID.test(stub) ? stub : undefined} />
    </AppShell>
  );
}
