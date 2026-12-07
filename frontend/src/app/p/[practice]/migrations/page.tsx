import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { mm } from "@/migrations/messages";
import { MigrationsBoard } from "@/migrations/MigrationsBoard";

interface Params {
  practice: string;
}

/** Practice public id (UUID). */
const PRACTICE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(mm.title)} · Numo9` };
}

/** Migrations board (T-01-T52), `/p/:practice/migrations`: client organisations moving from
 * Xero with their stage, difference with Xero and readiness. */
export default async function MigrationsPage({ params }: { params: Promise<Params> }) {
  const { practice } = await params;
  if (!PRACTICE_ID.test(practice)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(mm.crumb)}>
      <MigrationsBoard practice={practice} />
    </AppShell>
  );
}
