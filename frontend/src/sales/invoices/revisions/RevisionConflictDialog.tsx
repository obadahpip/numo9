"use client";

/**
 * The revision conflict (D-03b-T22): someone saved the invoice after this editor opened it, so
 * the server refused with 409 (`sales.revision.conflict`) and wrote nothing. The dialog says who
 * saved which revision and when ("Dana Fox saved revision 101-1 2 minutes ago — reload to
 * continue"), and **never loses the editor's own input**: it is shown as text (read-only, ready
 * to select) and "Copy my changes" puts it on the clipboard — the focused, safe button. "View
 * their changes" shows the diff of their revision; "Reload" loads the invoice as saved now and
 * keeps revision mode (and the reason) so the changes can be applied again.
 */
import { Button, Dialog } from "@numo9/ui";
import { useEffect, useId, useState, type ReactNode } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";

import { im } from "../messages";
import { revisionsApi, type RevisionInput, type RevisionRow } from "./api";
import { rm } from "./messages";

/** The editor's own input as plain text (what "Copy my changes" copies). */
export function inputText(fm: FormatMessage, number: string, input: RevisionInput): string {
  const field = (label: string, value: string | null | undefined) =>
    value ? [fm(rm.textField, { label, value })] : [];
  return [
    fm(rm.textTitle, { number }),
    fm(rm.textReason, { reason: input.reason || "—" }),
    ...field(fm(im.date), input.date),
    ...field(fm(im.dueDate), input.due_date),
    ...field(fm(im.reference), input.reference),
    ...field(fm(im.notes), input.notes),
    ...(input.lines ?? []).map((line, index) =>
      fm(rm.textLine, {
        n: index + 1,
        description: line.description,
        quantity: line.quantity,
        price: line.unit_price,
        discount:
          line.discount_type === "none" || !Number(line.discount_value)
            ? ""
            : fm(rm.textDiscount, {
                value:
                  line.discount_type === "percent"
                    ? `${line.discount_value}%`
                    : line.discount_value,
              }),
      }),
    ),
  ].join("\n");
}

/** Whole minutes since `iso` (never negative). */
export function minutesSince(iso: string, now: number = Date.now()): number {
  return Math.max(0, Math.floor((now - new Date(iso).getTime()) / 60_000));
}

export interface RevisionConflictDialogProps {
  org: string;
  invoiceId: string;
  number: string;
  /** The editor's input that wasn't saved. */
  input: RevisionInput;
  onReload: () => void;
  onClose: () => void;
  busy?: boolean;
  /** The diff of their revision (`RevisionDiff`). */
  diff: (revision: number, against: number) => ReactNode;
}

export function RevisionConflictDialog({
  org,
  invoiceId,
  number,
  input,
  onReload,
  onClose,
  busy = false,
  diff,
}: Readonly<RevisionConflictDialogProps>) {
  const fm = useFormatMessage();
  const ids = useId();
  const [theirs, setTheirs] = useState<RevisionRow | null | "unknown">(null);
  const [showing, setShowing] = useState(false);
  const [copy, setCopy] = useState<"" | "done" | "failed">("");
  const text = inputText(fm, number, input);

  useEffect(() => {
    let live = true;
    void revisionsApi.list(org, invoiceId).then((result) => {
      if (!live) return;
      const newest = result.status === 200 ? result.body.revisions?.[0] : undefined;
      setTheirs(newest ?? "unknown");
    });
    return () => {
      live = false;
    };
  }, [org, invoiceId]);

  async function copyInput() {
    try {
      await navigator.clipboard.writeText(text);
      setCopy("done");
    } catch {
      setCopy("failed");
      const area = document.getElementById(`${ids}-text`) as HTMLTextAreaElement | null;
      area?.focus();
      area?.select();
    }
  }

  const known = theirs !== null && theirs !== "unknown" ? theirs : null;
  return (
    <Dialog
      open
      size="lg"
      dismissible={false}
      onOpenChange={(open) => (open ? undefined : onClose())}
      title={fm(rm.conflictTitle)}
      description={
        known
          ? fm(rm.conflictBody, {
              name: known.created_by || fm(rm.someone),
              number: known.number_display,
              when: fm(rm.conflictWhen, { minutes: minutesSince(known.created_at) }),
            })
          : fm(rm.conflictUnknown)
      }
      closeLabel={fm(rm.close)}
      footer={
        <>
          <Button onClick={() => void copyInput()} autoFocus>
            {fm(rm.copy)}
          </Button>
          {known && known.revision > 0 ? (
            <Button variant="ghost" onClick={() => setShowing((on) => !on)} aria-expanded={showing}>
              {showing ? fm(rm.hideTheirs) : fm(rm.viewTheirs)}
            </Button>
          ) : null}
          <Button variant="primary" onClick={onReload} loading={busy}>
            {fm(rm.reload)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3" data-revision-conflict="">
        <p>{fm(rm.conflictKeep)}</p>
        <label htmlFor={`${ids}-text`} className="font-medium">
          {fm(rm.yourChanges)}
        </label>
        <textarea
          id={`${ids}-text`}
          readOnly
          value={text}
          rows={Math.min(10, text.split("\n").length + 1)}
          className="rounded-md border border-border bg-surface-subtle p-2 font-mono text-xs text-fg"
        />
        <p role="status" className="text-sm">
          {copy === "done" ? fm(rm.copied) : copy === "failed" ? fm(rm.copyFailed) : ""}
        </p>
        {showing && known ? diff(known.revision, known.revision - 1) : null}
      </div>
    </Dialog>
  );
}
