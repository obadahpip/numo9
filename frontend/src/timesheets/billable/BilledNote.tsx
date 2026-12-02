"use client";

/** The billed badge of an invoice's lines (J-03-T08): the lines carrying billed time or
 * expenses, each marked Billed, and what removing one does. Nothing when no line carries any. */
import { Badge } from "@numo9/ui";

import { useFormatMessage } from "@/i18n";
import type { Invoice } from "@/sales/invoices/api";

import { bm } from "./messages";

export function BilledNote({ invoice }: { invoice: Invoice | null }) {
  const fm = useFormatMessage();
  const billed = (invoice?.lines ?? []).filter((line) => line.billable_key);
  if (!billed.length) return null;
  return (
    <section
      className="flex flex-col gap-1 rounded-md bg-surface-subtle p-3 text-sm"
      data-billed-lines=""
    >
      <p>{fm(bm.billedLines, { lines: billed.length })}</p>
      <ul className="flex flex-col gap-1">
        {billed.map((line) => (
          <li key={line.id} className="flex items-center gap-2">
            <Badge tone="success">{fm(bm.billed)}</Badge>
            <span>{line.description}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}
