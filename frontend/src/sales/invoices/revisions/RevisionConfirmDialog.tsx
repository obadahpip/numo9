"use client";

/**
 * The revision confirmation (D-03b-T19): before saving, the server runs the revision and rolls it
 * back (`POST revisions/preview`) — the dialog shows exactly those figures: "AR for Acme −113.00
 * · GST/HST −13.00 · Reverses JE 1045 · Posts JE 1046", the total before → after, the credit
 * released to the customer when the new total is below what was paid, and the late adjustment.
 * Back to editing is the focused (safe) button (§3.5).
 */
import { Button, Dialog, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";

import type { RevisionPreview } from "./api";
import { plainAmount, signedAmount } from "./format";
import { rm } from "./messages";

/** Between the deltas (decoration: each delta is its own list item). */
const SEPARATOR = "\u00b7";

/** The consequence line of the preview, in order: AR, each tax account, the two journals. */
export function deltaItems(
  preview: RevisionPreview,
  fm: ReturnType<typeof useFormatMessage>,
  locale: AppLocale,
): string[] {
  return [
    fm(rm.deltaAr, {
      customer: preview.ar.customer.name,
      amount: signedAmount(preview.ar.delta, locale),
    }),
    ...preview.tax.map((tax) =>
      fm(rm.deltaTax, { role: tax.role, name: tax.name, amount: signedAmount(tax.delta, locale) }),
    ),
    ...(preview.journals.reverses
      ? [fm(rm.deltaReverses, { number: preview.journals.reverses.number })]
      : []),
    fm(rm.deltaPosts, { number: preview.journals.posts.number }),
  ];
}

export interface RevisionConfirmDialogProps {
  preview: RevisionPreview | null;
  busy: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function RevisionConfirmDialog({
  preview,
  busy,
  onConfirm,
  onCancel,
}: Readonly<RevisionConfirmDialogProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  if (!preview) return null;
  const items = deltaItems(preview, fm, locale);
  const released = Number(preview.credit_released) > 0;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? undefined : onCancel())}
      title={fm(rm.confirmTitle, { number: preview.number_display })}
      description={fm(rm.confirmIntro)}
      closeLabel={fm(rm.close)}
      footer={
        <>
          <Button variant="ghost" onClick={onCancel} disabled={busy} autoFocus>
            {fm(rm.backToEditing)}
          </Button>
          <Button variant="primary" onClick={onConfirm} loading={busy}>
            {fm(rm.confirmSave, { number: preview.number_display })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-revision-preview="">
        <ul
          className="flex flex-wrap gap-x-2 gap-y-1 font-semibold"
          aria-label={fm(rm.consequences)}
          data-revision-deltas={items.join(" · ")}
        >
          {items.map((item, index) => (
            <li key={item} className="inline-flex gap-2">
              {index > 0 ? <span aria-hidden="true">{SEPARATOR}</span> : null}
              <span>{item}</span>
            </li>
          ))}
        </ul>
        <p>
          {fm(rm.confirmTotal, {
            before: plainAmount(preview.totals.total.before, locale),
            after: plainAmount(preview.totals.total.after, locale),
            delta: signedAmount(preview.totals.total.delta, locale),
          })}
        </p>
        {released ? (
          <p data-credit-released={preview.credit_released}>
            {fm(rm.creditReleased, {
              amount: plainAmount(preview.credit_released, locale),
              customer: preview.ar.customer.name,
            })}
          </p>
        ) : null}
        {preview.late_adjustment ? <p>{fm(rm.confirmLate)}</p> : null}
      </div>
    </Dialog>
  );
}
