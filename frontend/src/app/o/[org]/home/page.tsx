import { notFound } from "next/navigation";

import { NoBankPrompt } from "@/banking/NoBankPrompt";
import { AppShell } from "@/components/AppShell";
import { DashboardScreen } from "@/dashboard/org/DashboardScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Organisation home (K-05-T07), `/o/:org/home`: the no-bank prompt (F-01) and the dashboard. */
export default async function OrganisationHomePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="home">
      <div className="mb-6">
        <NoBankPrompt org={org} />
      </div>
      <DashboardScreen org={org} />
    </AppShell>
  );
}
