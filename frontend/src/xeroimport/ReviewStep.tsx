"use client";

/**
 * Review mappings step (T-01-T27 / T28, wireframes 703–704): "Prepare the review" runs the mappers
 * on the server once, then one tab per kind — Accounts (T-01-T27) and the other tabs
 * (T-01-T28, ``renderTabs``).
 */
import { Button } from "@numo9/ui";
import { useState } from "react";

import { useFormatMessage } from "@/i18n";

import { xeroImportApi, type Batch } from "./api";
import { xm } from "./messages";
import { ReviewAccounts } from "./ReviewAccounts";

export interface ReviewStepProps {
  org: string;
  batch: Batch;
  reload: () => Promise<void>;
}

export function ReviewStep({ org, batch, reload }: ReviewStepProps) {
  const fm = useFormatMessage();
  const [built, setBuilt] = useState(Boolean(batch.stats.decisions));
  const [busy, setBusy] = useState(false);

  if (!built) {
    return (
      <div className="grid gap-3">
        <p>{fm(xm.prepareIntro)}</p>
        <Button
          loading={busy}
          onClick={async () => {
            setBusy(true);
            const answer = await xeroImportApi.build(org, batch.id).catch(() => null);
            setBusy(false);
            if (answer?.status === 200) {
              setBuilt(true);
              await reload();
            }
          }}
        >
          {fm(xm.prepare)}
        </Button>
      </div>
    );
  }
  return <ReviewAccounts org={org} batchId={batch.id} />;
}
