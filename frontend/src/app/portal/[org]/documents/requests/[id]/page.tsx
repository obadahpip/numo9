import { PortalRequest } from "@/portal/documents/PortalDocuments";

/** `/portal/<org>/documents/requests/<id>` — the O-03 checklist inside the portal (O-05-T13). */
export default async function PortalRequestPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <PortalRequest id={id} />;
}
