"use client";

/** The credit note page (D-06-T09): the editor, with the router for the new credit note's URL,
 * behind the credit notes feature key — a package without it shows the locked panel in place,
 * the URL unchanged (gap-14). */
import { useRouter } from "next/navigation";

import { Gated } from "@/catalogue/Gated";

import { CREDIT_NOTES_READ } from "./api";
import { CreditNoteEditor } from "./CreditNoteEditor";

export function CreditNoteScreen({ org, id }: { org: string; id?: string }) {
  const router = useRouter();
  return (
    <Gated feature={CREDIT_NOTES_READ} headingLevel={1}>
      <CreditNoteEditor org={org} id={id} navigate={(href) => router.replace(href)} />
    </Gated>
  );
}
