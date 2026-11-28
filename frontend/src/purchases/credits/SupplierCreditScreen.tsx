"use client";

/** The supplier credit page (E-03-T09): the editor, with the router for the new credit's URL. */
import { useRouter } from "next/navigation";

import { SupplierCreditEditor } from "./SupplierCreditEditor";

export function SupplierCreditScreen({ org, id }: { org: string; id?: string }) {
  const router = useRouter();
  return <SupplierCreditEditor org={org} id={id} navigate={(href) => router.replace(href)} />;
}
