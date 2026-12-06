import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { EngagementPage } from "@/practice-engagements/EngagementPage";
import { m } from "@/practice-engagements/messages";

interface Params {
  practice: string;
  engagement: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · ${fm(m.breadcrumb)}` };
}

/** One engagement (O-02-T14), `/p/:practice/engagements/:engagement`. */
export default async function PracticeEngagementPage({ params }: { params: Promise<Params> }) {
  const { practice, engagement } = await params;
  if (!UUID.test(practice) || !UUID.test(engagement)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <EngagementPage engagementId={engagement} />
    </AppShell>
  );
}
