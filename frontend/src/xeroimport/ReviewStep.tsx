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
import { DecisionTab } from "./ReviewTabs";

const TABS = ["account", "tax", "contact", "item", "asset"] as const;
const TAB_LABELS = {
  account: xm.tabAccounts,
  tax: xm.tabTax,
  contact: xm.tabContacts,
  item: xm.tabItems,
  asset: xm.tabAssets,
} as const;

export interface ReviewStepProps {
  org: string;
  batch: Batch;
  reload: () => Promise<void>;
}

export function ReviewStep({ org, batch, reload }: ReviewStepProps) {
  const fm = useFormatMessage();
  const [built, setBuilt] = useState(Boolean(batch.stats.decisions));
  const [busy, setBusy] = useState(false);
  const [tab, setTab] = useState<(typeof TABS)[number]>("account");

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
  return (
    <div className="grid gap-3">
      <div role="tablist" aria-label={fm(xm.reviewTabs)} className="flex flex-wrap gap-2">
        {TABS.map((key) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={tab === key}
            className={`min-h-touch-target rounded-md border px-3 text-sm ${
              tab === key
                ? "border-transparent bg-tone-note font-semibold text-tone-ink"
                : "border-border hover:bg-tone-tint"
            }`}
            onClick={() => setTab(key)}
          >
            {fm(TAB_LABELS[key])}
          </button>
        ))}
      </div>
      <div role="tabpanel">
        {tab === "account" ? (
          <ReviewAccounts org={org} batchId={batch.id} />
        ) : (
          <DecisionTab key={tab} org={org} batchId={batch.id} kind={tab} />
        )}
      </div>
    </div>
  );
}
