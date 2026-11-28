"use client";

/**
 * "Credit this invoice" (D-06-T09) on an approved invoice that isn't void: one click makes a draft
 * credit note copying the invoice's current revision (D-06-T02) and opens it. A package without
 * credit notes shows the locked panel in place (gap-14).
 */
import { Button, type FeatureDecision } from "@numo9/ui";
import { useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";

import type { InvoiceStatus } from "../invoices/api";
import { creditNotesApi, creditNoteUrl } from "./api";
import { cnm } from "./messages";

const CREDITABLE = new Set<InvoiceStatus>(["approved", "sent", "partially_paid", "paid"]);

export function canCredit(status: InvoiceStatus | undefined): boolean {
  return Boolean(status && CREDITABLE.has(status));
}

export function CreditThisInvoice({
  org,
  invoice,
  navigate,
}: Readonly<{
  org: string;
  invoice: { id: string; status: InvoiceStatus } | null;
  navigate: (href: string) => void;
}>) {
  const fm = useFormatMessage();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  if (!invoice || !canCredit(invoice.status)) return null;
  if (gated) return <GatedPanel decision={gated} />;
  const credit = async () => {
    if (busy) return;
    setBusy(true);
    setError(null);
    const result = await creditNotesApi.fromInvoice(org, invoice.id);
    setBusy(false);
    if (result.status === 201) return navigate(creditNoteUrl(org, result.body.id));
    const decision = result.status === 402 ? decisionFromError(result.body) : null;
    if (decision) setGated(decision);
    else setError(firstError(result.body) ?? fm(cnm.failed));
  };
  return (
    <div className="flex flex-wrap items-center gap-3" data-credit-this-invoice="">
      <Button type="button" variant="secondary" disabled={busy} onClick={() => void credit()}>
        {busy ? fm(cnm.busy) : fm(cnm.creditInvoice)}
      </Button>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}
