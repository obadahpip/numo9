"use client";

import { Button, Dialog, INPUT_BASE, RadioGroup } from "@numo9/ui";
import { useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { engagementsApi, refusal, type EngagementDetail } from "./api";
import { m } from "./messages";

/**
 * Cancel an engagement (O-02-T15): a reason is required; a billed engagement first asks what
 * happens to its invoice — issue a credit note (D-06, from the invoice in the practice's books,
 * linked here) or keep it — and sends the decision with the move (the server refuses a billed
 * cancellation without it: practice.engagement.credit_note_decision).
 */
export function CancelDialog({
  engagement,
  onClose,
  onCancelled,
}: {
  engagement: EngagementDetail;
  onClose: () => void;
  onCancelled: (engagement: EngagementDetail) => void;
}) {
  const t = useFormatMessage();
  const [reason, setReason] = useState("");
  const [decision, setDecision] = useState("");
  const [error, setError] = useState("");
  const id = useId();
  const billed = engagement.invoice !== null;
  const ready = reason.trim() !== "" && (!billed || decision !== "");

  const submit = async () => {
    const result = await engagementsApi.transition(
      engagement.id,
      "cancelled",
      reason,
      billed ? { credit_note: decision } : {},
    );
    if (result.status === 200) onCancelled(result.body);
    else setError(refusal(result) ?? t(m.failed));
  };

  const invoice = engagement.invoice;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={t(m.cancelTitle, { number: engagement.number })}
      closeLabel={t(m.close)}
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {t(m.keepEngagement)}
          </Button>
          <Button variant="danger" disabled={!ready} onClick={() => void submit()}>
            {t(m.cancelConfirm)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        <label htmlFor={`${id}-reason`} className="text-sm font-semibold text-fg">
          {t(m.cancelReason)}
        </label>
        <textarea
          id={`${id}-reason`}
          rows={3}
          className={`${INPUT_BASE} border-border py-2`}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
        {billed && invoice ? (
          <div className="flex flex-col gap-2" data-credit-note-decision="">
            <p className="text-sm">
              {t(m.cancelBilled, { number: invoice.number || t(m.invoiceDraft) })}
            </p>
            <RadioGroup
              aria-label={t(m.cancelBilled, { number: invoice.number || t(m.invoiceDraft) })}
              value={decision}
              onValueChange={setDecision}
              options={[
                { value: "issue", label: t(m.creditIssue) },
                { value: "keep", label: t(m.creditKeep) },
              ]}
            />
            {decision === "issue" && invoice.organisation ? (
              <a
                className="text-sm font-semibold text-fg underline"
                href={`/o/${invoice.organisation}/sales/invoices/${invoice.id}`}
              >
                {t(m.openInvoice)}
              </a>
            ) : null}
          </div>
        ) : null}
        {error ? (
          <p role="alert" className="text-sm font-medium text-fg-danger">
            {error}
          </p>
        ) : null}
      </div>
    </Dialog>
  );
}
