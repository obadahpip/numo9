import { ThreadView } from "@/portal/messages/PortalMessages";

/** `/portal/<org>/messages/<id>` — one conversation (O-05-T10). */
export default async function PortalThreadPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <ThreadView id={id} />;
}
