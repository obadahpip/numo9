"use client";

/** The asset page (I-01-T17): the form with the router's navigation. */
import { useRouter } from "next/navigation";

import { AssetForm } from "./AssetForm";

export function AssetFormScreen({
  org,
  id,
  documentId,
}: {
  org: string;
  id?: string;
  documentId?: string | null;
}) {
  const router = useRouter();
  return (
    <AssetForm
      org={org}
      id={id}
      documentId={documentId}
      navigate={(href) => router.replace(href)}
    />
  );
}
