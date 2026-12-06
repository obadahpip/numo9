import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { EngagementsScreen } from "@/practice-engagements/EngagementsScreen";
import { m } from "@/practice-engagements/messages";

interface Params {
  practice: string;
}

/** Practice public id (UUID). */
const PRACTICE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · ${fm(m.breadcrumb)}` };
}

/** The practice's engagements (O-02-T12…T13), `/p/:practice/engagements`. */
export default async function PracticeEngagementsPage({ params }: { params: Promise<Params> }) {
  const { practice } = await params;
  if (!PRACTICE_ID.test(practice)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <EngagementsScreen practice={practice} />
    </AppShell>
  );
}
