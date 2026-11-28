"use client";

/** The recurring bill page (E-03-T08): the template editor with the preview of its next bill, and
 * the history tab of the bills it generated and the dates it skipped — the recurring invoice
 * page's layout and shared parts. */
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";

import { RecurringTabs } from "@/documents/recurring/RecurringParts";
import { RunHistory } from "@/documents/recurring/RunHistory";
import { useFormatMessage } from "@/i18n";

import { recurringBillsApi, type RecurringBillRun } from "./api";
import { RecurringBillEditor } from "./RecurringBillEditor";
import { RecurringBillPreview } from "./RecurringBillPreview";
import { rbm } from "./messages";

export function RecurringBillHistory({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const load = useCallback((page: number) => recurringBillsApi.history(org, id, page), [org, id]);
  return (
    <RunHistory<RecurringBillRun>
      load={load}
      documentOf={(run) =>
        run.bill ? { number: run.bill.number, total: run.bill.total, url: run.bill.url } : null
      }
      labels={{
        title: fm(rbm.historyTitle),
        failed: fm(rbm.historyFailed),
        retry: fm(rbm.retry),
        empty: fm(rbm.historyEmpty),
        counts: (created, skipped) => fm(rbm.generatedCount, { created, skipped }),
        date: fm(rbm.historyDate),
        outcome: fm(rbm.historyOutcome),
        document: fm(rbm.historyBill),
        total: fm(rbm.previewTotal),
        draft: fm(rbm.historyDraft),
        runStatus: (status) => fm(rbm.runStatus, { status }),
        previous: fm(rbm.previous),
        next: fm(rbm.next),
      }}
    />
  );
}

export function RecurringBillScreen({ org, id }: { org: string; id?: string }) {
  const router = useRouter();
  const fm = useFormatMessage();
  const [tab, setTab] = useState<"template" | "history">("template");
  const editor = (
    <RecurringBillEditor
      org={org}
      id={id}
      navigate={(href) => router.replace(href)}
      aside={(template, refresh) => (
        <RecurringBillPreview org={org} id={template.id} refresh={refresh} />
      )}
    />
  );
  if (!id) return editor;
  return (
    <div className="flex flex-col gap-4">
      <RecurringTabs
        label={fm(rbm.listTitle)}
        tabs={[
          { key: "template", label: fm(rbm.templateTab) },
          { key: "history", label: fm(rbm.historyTab) },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "template" ? editor : <RecurringBillHistory org={org} id={id} />}
    </div>
  );
}
