"use client";

/** The invoice page (D-03a-T13, T14, T16): the editor with its period ribbon, action bar and
 * credit-limit check; Edit on a posted invoice opens revision mode (D-03b-T18);
 * a posted invoice that owes money offers Record payment (D-05-T10) and "Credit this invoice"
 * (D-06-T09) and its reminders — log, pause, dispute (D-07-T11); a revised
 * invoice has the revision selector and its history, and `?revision=n` shows a superseded
 * revision as issued, with what changed (D-03b-T20, T21). */
import { useRouter } from "next/navigation";
import { useState } from "react";

import { InvoiceOnlinePayments } from "@/payments/InvoiceOnlinePayments";

import { CreditThisInvoice } from "../credit-notes/CreditThisInvoice";
import { CreditLimitCheck } from "../CreditLimitBanner";
import { InvoicePaymentPanel } from "../payments/InvoicePaymentPanel";
import { InvoiceReminders } from "../reminders/InvoiceReminders";
import { invoiceUrl } from "./api";
import { InvoiceActionBar } from "./InvoiceActionBar";
import { InvoiceEditor } from "./InvoiceEditor";
import { PeriodRibbon } from "./PeriodRibbon";
import { revisionsApi } from "./revisions/api";
import { RevisionDiff } from "./revisions/RevisionDiff";
import {
  InvoiceRevisionHistory,
  InvoiceRevisionSelector,
  RevisionView,
  useRevisionList,
} from "./revisions/RevisionHistory";
import { RevisionActions, RevisionNotice, useRevisionMode } from "./revisions/RevisionMode";

export function InvoiceScreen({
  org,
  id,
  revision: initial,
  customer,
  billableProject,
}: {
  org: string;
  id?: string;
  /** A revision to open (`?revision=n`); the current one when it is. */
  revision?: number;
  /** A new invoice's customer (`?customer=`, J-03-T08). */
  customer?: string;
  /** Open the billable items picker on a project (`?billable=`, "Invoice unbilled", J-03-T08). */
  billableProject?: string;
}) {
  const router = useRouter();
  const navigate = (href: string) => router.replace(href);
  const revision = useRevisionMode();
  const [viewing, setViewing] = useState<number | null>(initial ?? null);
  const [switched, setSwitched] = useState(false);
  const list = useRevisionList(org, id && viewing !== null ? id : null, viewing ?? "");

  const select = (n: number, current: boolean) => {
    if (!id) return;
    setViewing(current ? null : n);
    setSwitched(true);
    const href = invoiceUrl(org, id) + (current ? "" : `?revision=${n}`);
    window.history.replaceState(null, "", href);
  };
  const pdf = (n: number) => revisionsApi.pdfUrl(org, id ?? "", n);
  const diff = (n: number, against: number) =>
    id ? <RevisionDiff org={org} id={id} revision={n} against={against} /> : null;

  // A superseded revision, read-only (the current one opens the editor).
  const listed = list && list !== "failed" ? list : null;
  const shownIsCurrent = listed ? listed.current === viewing : false;
  if (id && viewing !== null && !shownIsCurrent) {
    return (
      <RevisionView
        list={list}
        revision={viewing}
        pdf={pdf}
        onSelect={(n) => select(n, listed?.current === n)}
        focusSelector={switched}
        diff={diff}
      />
    );
  }

  return (
    <InvoiceEditor
      org={org}
      id={id}
      navigate={navigate}
      revising={revision.revising}
      initialCustomer={customer}
      billableProject={billableProject}
      ribbon={(invoice, _date, refresh) => (
        <>
          {revision.revising ? null : (
            <InvoiceRevisionSelector
              org={org}
              invoice={invoice}
              onSelect={(n) => select(n, n === invoice?.revision)}
              focusOnMount={switched}
            />
          )}
          <PeriodRibbon org={org} id={invoice?.id ?? null} refresh={refresh} />
          {revision.revising && invoice ? (
            <RevisionNotice invoice={invoice} mode={revision} />
          ) : null}
        </>
      )}
      actions={(context) =>
        revision.revising ? (
          <RevisionActions org={org} context={context} mode={revision} diff={diff} />
        ) : (
          <>
            <InvoiceActionBar
              org={org}
              context={context}
              navigate={navigate}
              onRevise={revision.start}
            />
            {/* D-06-T09: a draft credit note from the current revision */}
            <CreditThisInvoice
              org={org}
              invoice={context.invoice}
              navigate={(href) => router.push(href)}
            />
          </>
        )
      }
      banners={(invoice, refresh) =>
        invoice && invoice.status === "draft" ? (
          <CreditLimitCheck org={org} id={invoice.id} version={refresh} />
        ) : (
          <>
            <InvoicePaymentPanel org={org} invoice={invoice} />
            {/* P-02-T15: online payments, pending PAD and the pay link */}
            {invoice ? <InvoiceOnlinePayments org={org} invoice={invoice.id} /> : null}
            {/* D-07-T11: the reminder log, pause and dispute */}
            <InvoiceReminders org={org} invoice={invoice} />
            <InvoiceRevisionHistory org={org} invoice={invoice} diff={diff} />
          </>
        )
      }
    />
  );
}
