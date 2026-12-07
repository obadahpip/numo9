import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DeadlinesPage } from "@/deadlines/DeadlinesPage";
import { m } from "@/deadlines/messages";
import { getFormatMessage } from "@/i18n/server";

interface Params {
  practice: string;
}

/** Practice public id (UUID). */
const PRACTICE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · ${fm(m.breadcrumb)}` };
}

/** The practice's deadline calendar (O-04-T14 … T15), `/p/:practice/deadlines`. */
export default async function PracticeDeadlinesPage({ params }: { params: Promise<Params> }) {
  const { practice } = await params;
  if (!PRACTICE_ID.test(practice)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <DeadlinesPage practice={practice} />
    </AppShell>
  );
}
