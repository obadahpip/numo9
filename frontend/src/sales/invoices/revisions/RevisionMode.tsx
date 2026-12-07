"use client";

/**
 * Revision mode (D-03b-T18): `Edit` on a posted invoice opens its form again, with the notice
 * "Editing a posted invoice creates revision 101-1. The original stays in history." (§3.4 flow
 * 2), the reason chips (price correction · quantity · tax · other) and the **required** reason:
 * Save revision without one names the field and moves focus to it — nothing is sent. Cancel
 * puts the invoice back as it was. A revision dated in a filed GST/HST period is refused naming
 * the period; the late-adjustment choice then appears (the tax difference goes on the next open
 * return, D-03b-T11). Save revision first asks the server what saving would post and shows it
 * for confirmation (D-03b-T19, `RevisionConfirmDialog`); only Confirm saves. Someone else saved
 * first (409) → the conflict dialog (D-03b-T22, `RevisionConflictDialog`): the input is kept.
 */
import { Button, Checkbox, cn } from "@numo9/ui";
import { useCallback, useId, useMemo, useState, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";
import { WatchHow } from "@/training/WatchHow";

import type { Invoice } from "../api";
import type { InvoiceActionContext } from "../InvoiceEditor";
import { nextRevisionNumber, revisionsApi, type RevisionInput, type RevisionPreview } from "./api";
import { rm } from "./messages";
import { RevisionConfirmDialog } from "./RevisionConfirmDialog";
import { RevisionConflictDialog } from "./RevisionConflictDialog";

export type ReasonKind = "price" | "quantity" | "tax" | "other";

export const REASON_KINDS: readonly ReasonKind[] = ["price", "quantity", "tax", "other"];

const KIND_LABELS = {
  price: rm.kindPrice,
  quantity: rm.kindQuantity,
  tax: rm.kindTax,
  other: rm.kindOther,
} as const;

/** The state of revision mode, shared by its notice (top of the form) and its actions. */
export interface RevisionModeState {
  revising: boolean;
  start: () => void;
  stop: () => void;
  kind: ReasonKind | null;
  setKind: (kind: ReasonKind | null) => void;
  reason: string;
  setReason: (reason: string) => void;
  /** The reason field's error. */
  error: string;
  setError: (error: string) => void;
  /** Dated in a filed tax period: the late-adjustment choice is offered. */
  offerLate: boolean;
  setOfferLate: (offer: boolean) => void;
  lateAdjustment: boolean;
  setLateAdjustment: (late: boolean) => void;
  /** The reason field's id (focus on error). */
  reasonId: string;
}

export function useRevisionMode(): RevisionModeState {
  const reasonId = useId();
  const [revising, setRevising] = useState(false);
  const [kind, setKind] = useState<ReasonKind | null>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [offerLate, setOfferLate] = useState(false);
  const [lateAdjustment, setLateAdjustment] = useState(false);
  const reset = useCallback(() => {
    setKind(null);
    setReason("");
    setError("");
    setOfferLate(false);
    setLateAdjustment(false);
  }, []);
  const start = useCallback(() => {
    reset();
    setRevising(true);
  }, [reset]);
  const stop = useCallback(() => {
    reset();
    setRevising(false);
  }, [reset]);
  return useMemo(
    () => ({
      revising,
      start,
      stop,
      kind,
      setKind,
      reason,
      setReason,
      error,
      setError,
      offerLate,
      setOfferLate,
      lateAdjustment,
      setLateAdjustment,
      reasonId,
    }),
    [revising, start, stop, kind, reason, error, offerLate, lateAdjustment, reasonId],
  );
}

/** The body of a revision: the form as it stands, the reason and the late-adjustment choice. */
export function revisionBody(
  context: InvoiceActionContext,
  mode: RevisionModeState,
): RevisionInput {
  const form = context.values();
  return {
    reason: mode.reason.trim(),
    ...(mode.lateAdjustment ? { late_adjustment: true } : {}),
    customer: form.customer,
    date: form.date,
    due_date: form.due_date ?? null,
    reference: form.reference,
    tax_mode: form.tax_mode,
    notes: form.notes,
    lines: form.lines,
  };
}

/** The revision-mode notice with the reason chips and the reason (top of the form). */
export function RevisionNotice({
  invoice,
  mode,
}: Readonly<{ invoice: Invoice; mode: RevisionModeState }>) {
  const fm = useFormatMessage();
  const ids = useId();
  const next = nextRevisionNumber(invoice.number, invoice.revision);
  const labels = useMemo(
    () => Object.fromEntries(REASON_KINDS.map((k) => [k, fm(KIND_LABELS[k])])),
    [fm],
  );

  const pick = (kind: ReasonKind) => {
    const chosen = mode.kind === kind ? null : kind;
    mode.setKind(chosen);
    // A chip fills an empty reason (or one that is another chip's text); "Other" asks for words.
    const prefilled = Object.values(labels).includes(mode.reason.trim()) || !mode.reason.trim();
    if (prefilled) mode.setReason(chosen && chosen !== "other" ? labels[chosen]! : "");
    if (chosen) mode.setError("");
    if (chosen === "other") document.getElementById(mode.reasonId)?.focus();
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border-accent bg-surface-accent-subtle p-4 text-sm text-fg"
      data-revision-mode={next}
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold">
        {fm(rm.modeTitle, { number: invoice.number_display || invoice.number })}
      </h2>
      <p>{fm(rm.notice, { next })}</p>
      {/* T-03-T15: the training chapter on revisions. */}
      <WatchHow topic="revision" />
      <div role="group" aria-label={fm(rm.kinds)} className="flex flex-wrap gap-2">
        {REASON_KINDS.map((kind) => (
          <button
            key={kind}
            type="button"
            aria-pressed={mode.kind === kind}
            onClick={() => pick(kind)}
            className={cn(
              "min-h-touch-target rounded-full border px-3 text-sm font-medium",
              mode.kind === kind
                ? "border-border-strong bg-surface-inverse text-fg-inverse"
                : "border-border bg-surface text-fg",
            )}
          >
            {labels[kind]}
          </button>
        ))}
      </div>
      <label htmlFor={mode.reasonId} className="font-medium">
        {fm(rm.reason)}
      </label>
      <textarea
        id={mode.reasonId}
        value={mode.reason}
        onChange={(event) => {
          mode.setReason(event.target.value);
          if (event.target.value.trim()) mode.setError("");
        }}
        rows={2}
        required
        aria-required="true"
        aria-invalid={mode.error ? true : undefined}
        aria-describedby={`${ids}-hint${mode.error ? ` ${ids}-error` : ""}`}
        className={cn(
          "-mt-2 rounded-md border bg-surface p-2 text-sm text-fg",
          mode.error ? "border-border-danger" : "border-border",
        )}
      />
      <p id={`${ids}-hint`} className="-mt-2 text-xs text-fg-muted">
        {fm(rm.reasonHint)}
      </p>
      {mode.error ? (
        <p id={`${ids}-error`} className="-mt-2 text-sm font-semibold text-fg-danger">
          {mode.error}
        </p>
      ) : null}
      {mode.offerLate ? (
        <Checkbox
          checked={mode.lateAdjustment}
          onCheckedChange={(checked) => mode.setLateAdjustment(checked === true)}
          label={fm(rm.lateAdjustment)}
        />
      ) : null}
    </section>
  );
}

export interface RevisionActionsProps {
  org: string;
  context: InvoiceActionContext;
  mode: RevisionModeState;
  /** The diff of a revision (the conflict dialog's "View their changes"). */
  diff?: (revision: number, against: number) => ReactNode;
}

/** Save revision · Cancel revision (the action bar while revising). */
export function RevisionActions({ org, context, mode, diff }: Readonly<RevisionActionsProps>) {
  const fm = useFormatMessage();
  const { invoice, busy } = context;
  const [checking, setChecking] = useState(false);
  const [preview, setPreview] = useState<RevisionPreview | null>(null);
  const [body, setBody] = useState<RevisionInput | null>(null);
  /** The input a 409 refused (never dropped: the conflict dialog shows and copies it). */
  const [conflict, setConflict] = useState<RevisionInput | null>(null);
  if (!invoice) return null;

  /** The reason is there; otherwise the field says so and takes the focus. */
  const explained = () => {
    if (mode.reason.trim()) return true;
    mode.setError(fm(rm.reasonRequired));
    document.getElementById(mode.reasonId)?.focus();
    return false;
  };

  const refused = (
    body: { code?: string; errors?: Record<string, string[]> } & object,
    status: number,
    sent: RevisionInput,
  ) => {
    if (status === 409) return setConflict(sent);
    if (body.code === "sales.invoice.filed_period") mode.setOfferLate(true);
    const reason = body.errors?.reason?.[0];
    if (reason) mode.setError(reason);
    context.refuse(body);
  };

  /** Save revision: what saving would post, for confirmation. */
  async function check() {
    if (busy || checking || !invoice || !explained()) return;
    const sent = revisionBody(context, mode);
    setChecking(true);
    context.setBusy(true);
    const result = await revisionsApi.preview(org, invoice.id, invoice.version, sent);
    context.setBusy(false);
    setChecking(false);
    if (result.status === 200) {
      setBody(sent);
      setPreview(result.body);
      return;
    }
    refused(result.body ?? {}, result.status, sent);
  }

  /** Confirm: save exactly what was previewed. */
  async function save() {
    if (busy || !invoice || !body) return;
    context.setBusy(true);
    const result = await revisionsApi.save(org, invoice.id, invoice.version, body);
    context.setBusy(false);
    setPreview(null);
    if (result.status === 201) {
      mode.stop();
      context.show(
        result.body.invoice,
        fm(rm.saved, { number: result.body.revision.number_display }),
      );
      return;
    }
    refused(result.body ?? {}, result.status, body);
  }

  /** Reload after a conflict: their version in the form, still revising, the reason kept. */
  async function reload() {
    if (!invoice) return;
    context.setBusy(true);
    const fresh = await context.reload();
    context.setBusy(false);
    if (!fresh) return;
    setConflict(null);
    context.show(fresh, fm(rm.reloaded, { number: fresh.number_display || fresh.number }));
  }

  return (
    <div
      role="toolbar"
      aria-label={fm(rm.actions)}
      className="flex flex-wrap items-center gap-3"
      data-revision-actions=""
    >
      <Button variant="primary" disabled={busy} onClick={() => void check()}>
        {checking ? fm(rm.checking) : busy ? fm(rm.saving) : fm(rm.save)}
      </Button>
      <Button
        variant="ghost"
        disabled={busy}
        onClick={() => {
          mode.stop();
          context.show(invoice);
        }}
      >
        {fm(rm.cancel)}
      </Button>
      <RevisionConfirmDialog
        preview={preview}
        busy={busy}
        onConfirm={() => void save()}
        onCancel={() => setPreview(null)}
      />
      {conflict ? (
        <RevisionConflictDialog
          org={org}
          invoiceId={invoice.id}
          number={invoice.number_display || invoice.number}
          input={conflict}
          busy={busy}
          onReload={() => void reload()}
          onClose={() => setConflict(null)}
          diff={diff ?? (() => null)}
        />
      ) : null}
    </div>
  );
}
