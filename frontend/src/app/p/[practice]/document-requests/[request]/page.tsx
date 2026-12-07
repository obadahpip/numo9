import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/practice-requests/messages";
import { RequestStatus } from "@/practice-requests/RequestStatus";

interface Params {
  practice: string;
  request: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · Numo9` };
}

/** One document request for the accountant (O-03-T10), `/p/:practice/document-requests/:request`. */
export default async function DocumentRequestPage({ params }: { params: Promise<Params> }) {
  const { practice, request } = await params;
  if (!UUID.test(practice) || !UUID.test(request)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <RequestStatus requestId={request} />
    </AppShell>
  );
}
