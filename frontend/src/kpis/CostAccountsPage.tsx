"use client";

/** The cost-accounts page (H-13-T07): heading, the card, a link back to the KPI dashboard. */
import Link from "next/link";

import { useFormatMessage } from "@/i18n";

import { CostAccountsCard } from "./CostAccountsCard";
import { cm } from "./costAccountsMessages";

export function CostAccountsPage({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  return (
    <div className="flex flex-col gap-4">
      <Link href={`/o/${org}/reports/kpis`} className="text-sm text-fg-accent underline">
        {fm(cm.back)}
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(cm.pageTitle)}</h1>
      <CostAccountsCard org={org} />
    </div>
  );
}
