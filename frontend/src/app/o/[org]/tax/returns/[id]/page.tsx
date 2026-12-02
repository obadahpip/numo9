import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ReturnWorksheet } from "@/tax/returns/ReturnWorksheet";

interface Params {
  org: string;
  id: string;
}

const UUID = /^[0-9a-f-]{1,64}$/i;

/** Tax → a return worksheet, GST/HST (G-03-T11, T12) or QST (G-04-T08). */
export default async function ReturnPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      {/* Part of every package with Tax (G-03-T15, gap-54); elsewhere the locked panel. */}
      <Gated feature="tax.returns.read" headingLevel={1}>
        <ReturnWorksheet org={org} id={id} />
      </Gated>
    </AppShell>
  );
}
