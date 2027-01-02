"use client";

import { cn } from "@numo9/ui";
import Link from "next/link";
import type { ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { portalHref } from "../nav";
import { usePortal } from "../PortalShell";
import { pm } from "./messages";

export type MoneyTab = "invoices" | "taxes" | "loans";

const TABS: { tab: MoneyTab; path: string; label: typeof pm.tabInvoices }[] = [
  { tab: "invoices", path: "money", label: pm.tabInvoices },
  { tab: "taxes", path: "money/taxes", label: pm.tabTaxes },
  { tab: "loans", path: "money/loans", label: pm.tabLoans },
];

/** The Money section (O-05-T06 … T08, wireframe o05-642): invoices, tax payments, loans. */
export function MoneySection({ tab, children }: { tab: MoneyTab; children: ReactNode }) {
  const fm = useFormatMessage();
  const { org } = usePortal();
  return (
    <div className="flex flex-col gap-4">
      <h1 className="page-title">{fm(pm.title)}</h1>
      <nav aria-label={fm(pm.tabs)}>
        <ul className="flex flex-wrap gap-2">
          {TABS.map((item) => (
            <li key={item.tab}>
              <Link
                href={portalHref(org, item.path)}
                aria-current={item.tab === tab ? "page" : undefined}
                className={cn(
                  "n9-press flex min-h-touch-target items-center rounded-md px-4 text-base font-medium",
                  item.tab === tab ? "bg-tone-note text-tone-ink" : "hover:bg-tone-tint",
                )}
              >
                {fm(item.label)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      {children}
    </div>
  );
}
