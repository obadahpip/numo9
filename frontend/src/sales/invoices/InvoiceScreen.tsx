"use client";

/** The invoice page (D-03a-T13, T14, T16): the editor with its period ribbon, action bar and
 * credit-limit check; Edit on a posted invoice opens revision mode (D-03b-T18);
 * a posted invoice that owes money offers Record payment (D-05-T10) and "Credit this invoice"
 * (D-06-T09). */
import { useRouter } from "next/navigation";

import { CreditThisInvoice } from "../credit-notes/CreditThisInvoice";
import { CreditLimitCheck } from "../CreditLimitBanner";
import { InvoicePaymentPanel } from "../payments/InvoicePaymentPanel";
import { InvoiceActionBar } from "./InvoiceActionBar";
import { InvoiceEditor } from "./InvoiceEditor";
import { PeriodRibbon } from "./PeriodRibbon";
import { RevisionActions, RevisionNotice, useRevisionMode } from "./revisions/RevisionMode";

export function InvoiceScreen({ org, id }: { org: string; id?: string }) {
  const router = useRouter();
  const navigate = (href: string) => router.replace(href);
  const revision = useRevisionMode();
  return (
    <InvoiceEditor
      org={org}
      id={id}
      navigate={navigate}
      revising={revision.revising}
      ribbon={(invoice, _date, refresh) => (
        <>
          <PeriodRibbon org={org} id={invoice?.id ?? null} refresh={refresh} />
          {revision.revising && invoice ? (
            <RevisionNotice invoice={invoice} mode={revision} />
          ) : null}
        </>
      )}
      actions={(context) =>
        revision.revising ? (
          <RevisionActions org={org} context={context} mode={revision} />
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
          <InvoicePaymentPanel org={org} invoice={invoice} />
        )
      }
    />
  );
}
