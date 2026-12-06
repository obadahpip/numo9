import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { OffboardingWizard } from "@/people/onboarding/OffboardingWizard";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** Offboarding wizard (M-04-T09), `/o/:org/people/employees/:id/offboarding`. */
export default async function OffboardingPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="people/employees">
      <OffboardingWizard org={org} workerId={id} />
    </AppShell>
  );
}
