"use client";

/**
 * The "Ready to file" checklist of a return (G-04-T06, T08): the blockers (uncoded bank lines,
 * draft invoices and bills in the period, critical exceptions, a return that doesn't tie to its
 * control accounts) and the warnings, each linking to where it is fixed. Shared by the GST/HST
 * and the QST worksheet.
 */
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { returnsApi, type ReturnChecklist as Checklist } from "./api";
import { retm } from "./messages";

export interface ReturnChecklistProps {
  org: string;
  returnId: string;
  /** Changes when the return changes (refetch). */
  version: string;
}

export function ReturnChecklist({ org, returnId, version }: ReturnChecklistProps) {
  const fm = useFormatMessage();
  const [data, setData] = useState<Checklist | null>(null);

  useEffect(() => {
    let live = true;
    void returnsApi.checklist(org, returnId).then((answer) => {
      if (!live) return;
      const body = answer.body as Checklist | undefined;
      setData(answer.status === 200 && body && Array.isArray(body.items) ? body : null);
    });
    return () => {
      live = false;
    };
  }, [org, returnId, version]);

  if (!data) return null;
  const failing = data.items.filter((item) => !item.ok);
  return (
    <section
      aria-labelledby="return-checklist"
      className="max-w-3xl rounded border border-border p-3 text-sm"
      data-testid="return-checklist"
      data-ready={data.ready ? "true" : "false"}
    >
      <h2 id="return-checklist" className="font-semibold">
        {fm(retm.checklistTitle)}
      </h2>
      <p className={data.ready ? "text-fg-success" : "text-fg-danger"}>
        {data.ready ? fm(retm.checklistReady) : fm(retm.checklistBlocked)}
      </p>
      {failing.length > 0 ? (
        <ul className="mt-2 flex flex-col gap-1">
          {failing.map((item) => (
            <li key={item.code} data-code={item.code} className="flex flex-wrap gap-2">
              <span
                className={
                  item.severity === "blocker"
                    ? "font-medium text-fg-danger"
                    : "font-medium text-fg-warning"
                }
              >
                {item.severity === "blocker"
                  ? fm(retm.checklistBlocker)
                  : fm(retm.checklistWarning)}
              </span>
              <span>{fm(retm.checklistItem, { label: item.label, count: item.count })}</span>
              {item.url ? <Link href={item.url}>{fm(retm.checklistFix)}</Link> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
