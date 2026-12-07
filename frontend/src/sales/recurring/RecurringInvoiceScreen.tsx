"use client";

/** The recurring invoice page (D-04-T08…T10): the template editor with the preview of its next
 * invoice, and the history tab of the invoices it generated and the dates it skipped. */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { RecurringTabs } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";
import { AutoCollectSetting } from "@/payments/AutoCollect";

import { RecurringHistory } from "./RecurringInvoiceList";
import { RecurringInvoiceEditor } from "./RecurringInvoiceEditor";
import { RecurringPreview } from "./RecurringPreview";
import { rim } from "./messages";

export function RecurringInvoiceScreen({ org, id }: { org: string; id?: string }) {
  const router = useRouter();
  const fm = useFormatMessage();
  const [tab, setTab] = useState<"template" | "history">("template");
  const editor = (
    <RecurringInvoiceEditor
      org={org}
      id={id}
      navigate={(href) => router.replace(href)}
      aside={(template, refresh) => (
        <div className="flex flex-col gap-4">
          <RecurringPreview org={org} id={template.id} refresh={refresh} />
          <AutoCollectSetting org={org} scope={{ kind: "recurring", id: template.id }} />
        </div>
      )}
    />
  );
  if (!id) return editor;
  return (
    <div className="flex flex-col gap-4">
      <RecurringTabs
        label={fm(rim.listTitle)}
        tabs={[
          { key: "template", label: fm(rim.templateTab) },
          { key: "history", label: fm(rim.historyTab) },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "template" ? editor : <RecurringHistory org={org} id={id} />}
    </div>
  );
}
