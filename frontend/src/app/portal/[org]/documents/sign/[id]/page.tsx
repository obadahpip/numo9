import { SignatureBlock } from "@/portal/documents/SignatureBlock";

/** `/portal/<org>/documents/sign/<letter>` — sign an engagement letter (O-05-T12). */
export default async function PortalSignPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SignatureBlock id={id} />;
}
