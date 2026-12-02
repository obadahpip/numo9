"use client";

/** The bill editor's side panels (E-02-T12…T14, I-01-T19), refreshed after every save. */
import { useEffect, useState } from "react";

import { BillAssetPanel } from "@/assets/BillAssetPanel";
import { useFormatMessage } from "@/i18n";
import { LandedCostPanel } from "@/inventory/LandedCostDialog";

import { billsApi, type Bill, type BillPreview } from "./api";
import { DuplicatePanel } from "./DuplicatePanel";
import { MatchPanel } from "./MatchPanel";
import { routing as r } from "./messages";

/** A posted bill (H-05-T14): its cost lines can be allocated to stock receipts. */
const POSTED: ReadonlySet<string> = new Set(["awaiting_payment", "partially_paid", "paid"]);

export function BillPanels({
  org,
  bill,
  refresh,
}: {
  org: string;
  bill: Bill | null;
  refresh: number;
}) {
  const fm = useFormatMessage();
  const [preview, setPreview] = useState<BillPreview | null>(null);
  useEffect(() => {
    setPreview(null);
    if (!bill) return;
    let cancelled = false;
    void billsApi.preview(org, bill.id).then((result) => {
      if (!cancelled && result.status === 200 && Array.isArray(result.body.duplicates))
        setPreview(result.body);
    });
    return () => {
      cancelled = true;
    };
  }, [org, bill, refresh]);
  if (!preview || !bill) return null;
  return (
    <div className="flex flex-col gap-3" data-bill-panels="">
      <section
        aria-labelledby="bill-routing"
        className="rounded-md border border-border bg-surface-subtle p-3 text-sm"
        data-routing={preview.routing.rule ?? ""}
      >
        <h2 id="bill-routing" className="font-semibold text-fg">
          {fm(r.title)}
        </h2>
        <p className="text-fg">{preview.routing.explanation || fm(r.noRule)}</p>
      </section>
      <MatchPanel rows={preview.match} />
      <DuplicatePanel org={org} suspects={preview.duplicates} />
      {/* I-01-T19: "Create asset" on the lines coded to fixed-asset accounts. */}
      <BillAssetPanel org={org} bill={bill} refresh={refresh} />
      {POSTED.has(bill.status) ? (
        <LandedCostPanel
          org={org}
          bill={bill.id}
          lines={bill.lines
            .filter((line) => !line.item && !line.po_line && Number(line.net) > 0)
            .map((line) => ({ id: line.id, description: line.description, amount: line.net }))}
        />
      ) : null}
    </div>
  );
}
