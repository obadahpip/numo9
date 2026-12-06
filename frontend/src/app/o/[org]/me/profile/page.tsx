import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ProfileScreen } from "@/selfservice/ProfileScreen";

interface Params {
  org: string;
}

/** Self-service profile (M-06-T05), `/o/:org/me/profile`: your details and change requests. */
export default async function SelfServiceProfilePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="me">
      <ProfileScreen org={org} />
    </AppShell>
  );
}
