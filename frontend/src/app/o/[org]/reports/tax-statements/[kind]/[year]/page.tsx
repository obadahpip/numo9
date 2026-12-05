import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { TaxStatements } from "@/reports/tax-statements/TaxStatements";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  kind: string;
  year: string;
}

const KINDS = ["income-statement", "balance-sheet"] as const;
type Kind = (typeof KINDS)[number];

/** Reports → tax-purpose statements (K-08-T12),
 * `/o/:org/reports/tax-statements/:kind/:year?view=side_by_side`. */
export default async function TaxStatementPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ view?: string }>;
}) {
  const { org, kind, year } = await params;
  const { view } = await searchParams;
  if (!ORG_SLUG.test(org) || !/^\d{4}$/.test(year) || !KINDS.includes(kind as Kind)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      {/* Part of the Tax product (feature tax.corporate.read); elsewhere the locked panel. */}
      <Gated feature="tax.corporate.read" headingLevel={1}>
        <TaxStatements
          org={org}
          kind={kind as Kind}
          year={Number(year)}
          initialView={view === "side_by_side" ? "side_by_side" : "tax"}
        />
      </Gated>
    </AppShell>
  );
}
