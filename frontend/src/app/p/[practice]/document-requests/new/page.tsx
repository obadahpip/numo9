import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/practice-requests/messages";
import { RequestBuilder } from "@/practice-requests/RequestBuilder";

interface Params {
  practice: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.newTitle)} · ${fm(m.breadcrumb)}` };
}

/** The document request builder (O-03-T09), `/p/:practice/document-requests/new`. */
export default async function NewDocumentRequestPage({ params }: { params: Promise<Params> }) {
  const { practice } = await params;
  if (!UUID.test(practice)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.breadcrumb)}>
      <RequestBuilder practice={practice} />
    </AppShell>
  );
}
