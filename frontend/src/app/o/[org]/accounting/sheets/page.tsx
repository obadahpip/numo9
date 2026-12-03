import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { SheetsList } from "@/sheets/SheetsList";

interface Params {
  org: string;
}

/** Sheets — working papers (L-01-T14), `/o/:org/accounting/sheets`. */
export default async function SheetsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/sheets">
      <SheetsList org={org} />
    </AppShell>
  );
}
