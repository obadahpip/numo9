import { notFound } from "next/navigation";

import { CaptureReview } from "@/capture/CaptureReview";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/i;

/** Split-view review of one captured document (E-05-T15), `/o/:org/purchases/capture/:id`. */
export default async function CaptureReviewPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="purchases/capture">
      <CaptureReview org={org} id={id} />
    </AppShell>
  );
}
