import { notFound } from "next/navigation";

import { CaptureInbox } from "@/capture/CaptureInbox";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Capture inbox (E-05-T17), `/o/:org/purchases/capture`: receipts and bills read from documents. */
export default async function CapturePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="purchases/capture">
      <CaptureInbox org={org} />
    </AppShell>
  );
}
