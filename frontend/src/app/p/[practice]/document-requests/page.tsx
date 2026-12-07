import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/practice-requests/messages";
import { RequestsList, type ListView } from "@/practice-requests/RequestsList";

interface Params {
  practice: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const VIEWS: ListView[] = ["all", "outstanding", "draft", "sent", "completed", "cancelled"];

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · Numo9` };
}

/** The practice's document requests (O-03-T10 / T13), `/p/:practice/document-requests`
 * (`?outstanding=yes&scope=mine` — the dashboard tile's drill-down; `?status=…`). */
export default async function DocumentRequestsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { practice } = await params;
  if (!UUID.test(practice)) notFound();
  const query = await searchParams;
  const status = typeof query.status === "string" ? (query.status as ListView) : "all";
  const view: ListView =
    query.outstanding === "yes" ? "outstanding" : VIEWS.includes(status) ? status : "all";
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <RequestsList practice={practice} initialView={view} initialMine={query.scope === "mine"} />
    </AppShell>
  );
}
