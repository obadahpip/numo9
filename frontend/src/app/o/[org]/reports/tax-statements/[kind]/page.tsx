import { notFound, redirect } from "next/navigation";

import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  kind: string;
}

/** `/o/:org/reports/tax-statements/:kind` → the current calendar year's statement (K-08-T12). */
export default async function TaxStatementYearless({ params }: { params: Promise<Params> }) {
  const { org, kind } = await params;
  if (!ORG_SLUG.test(org) || !["income-statement", "balance-sheet"].includes(kind)) notFound();
  redirect(`/o/${org}/reports/tax-statements/${kind}/${new Date().getFullYear()}`);
}
