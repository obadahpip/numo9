"use client";

import { Button, Dialog, Input } from "@numo9/ui";
import { useCallback, useEffect, useId, useState } from "react";

import { defineMessages, useFormatMessage } from "@/i18n";

import {
  firstError,
  parseRate,
  resolveRate,
  setOverride,
  type FieldErrors,
  type ResolvedRate,
} from "./api";

const m = defineMessages({
  label: {
    id: "currencies.rate.label",
    defaultMessage: "Exchange rate",
    description: "Accessible name of the document's rate line",
  },
  documentRate: {
    id: "currencies.rate.documentRate",
    defaultMessage: "1 {from} = {rate} {to} (entered on this document)",
    description: "Rate line when the document has its own rate",
  },
  fallback: {
    id: "currencies.rate.fallback",
    defaultMessage: "No rate was published on the document date: the prior business day's is used.",
    description: "Hint under a fallback rate",
  },
  missing: {
    id: "currencies.rate.missing",
    defaultMessage: "There's no {from} rate for {date}. Enter the rate to use.",
    description: "Rate line when no rate is known",
  },
  loading: {
    id: "currencies.rate.loading",
    defaultMessage: "Looking up the {from} rate…",
    description: "Loading",
  },
  change: { id: "currencies.rate.change", defaultMessage: "Change", description: "Button" },
  changeLabel: {
    id: "currencies.rate.changeLabel",
    defaultMessage: "Change the {from} rate",
    description: "Accessible name of the Change button",
  },
  dialogTitle: {
    id: "currencies.rate.dialogTitle",
    defaultMessage: "{from} rate for {date}",
    description: "Dialog title",
  },
  dialogDocument: {
    id: "currencies.rate.dialogDocument",
    defaultMessage: "This rate is used for this document only.",
    description: "Dialog text when the document keeps its own rate",
  },
  dialogDay: {
    id: "currencies.rate.dialogDay",
    defaultMessage:
      "This rate is saved for {date}: every document of that day uses it instead of the published rate. The change is recorded in the audit log.",
    description: "Dialog text when the rate is saved for the day",
  },
  rate: {
    id: "currencies.rate.rate",
    defaultMessage: "1 {from} = ? {to}",
    description: "Field label",
  },
  rateBad: {
    id: "currencies.rate.rateBad",
    defaultMessage: "Enter a rate above zero, e.g. 1.3684.",
    description: "Client-side error",
  },
  reason: { id: "currencies.rate.reason", defaultMessage: "Reason", description: "Field" },
  reasonNeeded: {
    id: "currencies.rate.reasonNeeded",
    defaultMessage: "Say why this rate replaces the published one.",
    description: "Client-side error",
  },
  save: { id: "currencies.rate.save", defaultMessage: "Use this rate", description: "Button" },
  cancel: { id: "currencies.rate.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "currencies.rate.close", defaultMessage: "Close", description: "Button" },
  failed: {
    id: "currencies.rate.failed",
    defaultMessage: "The rate couldn't be saved. Try again.",
    description: "Error",
  },
});

export interface DocumentRateProps {
  org: string;
  /** The document's currency; nothing is shown for the base currency. */
  currency: string | null | undefined;
  /** The document date (ISO). */
  date: string;
  /**
   * The organisation's base currency when the screen knows it (default CAD, the base of almost
   * every organisation): the rate is looked up only for another currency.
   */
  base?: string;
  /** The rate the document keeps itself (R-02), if any. */
  rate?: string | null;
  /**
   * Called with the rate typed in "Change" when the document keeps its own rate. Without it,
   * "Change" saves the rate for the date (an audited override, R-01-T05) and every document of
   * that day uses it.
   */
  onRateChange?: (rate: string) => void;
  /** Hide "Change" (read-only documents, people who may not manage rates). */
  readOnly?: boolean;
}

/**
 * The exchange-rate line of a document header (R-01-T10), e.g.
 * "1 USD = 1.3684 CAD (Bank of Canada, Nov 3, 2026) · Change": the rate the document's date uses
 * (resolver: the day's override, else the Bank of Canada rate, else the prior business day —
 * explained), or a prompt to enter one when none is known. Used by the invoice, bill and bank
 * account screens.
 */
export function DocumentRate({
  org,
  currency,
  date,
  base = "CAD",
  rate,
  onRateChange,
  readOnly = false,
}: Readonly<DocumentRateProps>) {
  const fm = useFormatMessage();
  const [resolved, setResolved] = useState<ResolvedRate | null>(null);
  const [missing, setMissing] = useState(false);
  const [loading, setLoading] = useState(false);
  const [changing, setChanging] = useState(false);
  const code = (currency ?? "").toUpperCase();
  const foreign = Boolean(code) && code !== base.toUpperCase();
  const validDate = /^\d{4}-\d{2}-\d{2}$/.test(date);

  const load = useCallback(async () => {
    if (!foreign || !validDate) return;
    setLoading(true);
    const answer = await resolveRate(org, { currency: code, date });
    setLoading(false);
    if (answer.status === 200) {
      setResolved(answer.body as ResolvedRate);
      setMissing(false);
    } else if (answer.status === 404) {
      setResolved(null);
      setMissing(true);
    }
  }, [org, code, date, foreign, validDate]);
  useEffect(() => {
    void load();
  }, [load]);

  if (!foreign || (resolved?.source === "identity" && !rate)) return null;
  const to = resolved?.to ?? base;
  let text: string;
  if (rate) text = fm(m.documentRate, { from: code, rate, to });
  else if (resolved) text = resolved.label;
  else if (missing) text = fm(m.missing, { from: code, date });
  else text = fm(m.loading, { from: code });

  return (
    <div
      role="group"
      aria-label={fm(m.label)}
      aria-busy={loading || undefined}
      className="flex flex-col gap-1 text-sm"
      data-document-rate={code}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className={missing && !rate ? "text-fg-danger" : "text-fg"} data-rate-text="">
          {text}
        </span>
        {readOnly ? null : (
          <Button
            size="sm"
            variant="link"
            aria-label={fm(m.changeLabel, { from: code })}
            onClick={() => setChanging(true)}
          >
            {fm(m.change)}
          </Button>
        )}
      </div>
      {!rate && resolved?.is_fallback ? (
        <span className="text-xs text-fg-muted">{fm(m.fallback)}</span>
      ) : null}
      {changing ? (
        <ChangeDialog
          org={org}
          from={code}
          to={to}
          date={date}
          initial={rate ?? resolved?.rate ?? ""}
          forDocument={Boolean(onRateChange)}
          onClose={() => setChanging(false)}
          onSaved={(value) => {
            setChanging(false);
            if (onRateChange) onRateChange(value);
            else void load();
          }}
        />
      ) : null}
    </div>
  );
}

function ChangeDialog({
  org,
  from,
  to,
  date,
  initial,
  forDocument,
  onClose,
  onSaved,
}: Readonly<{
  org: string;
  from: string;
  to: string;
  date: string;
  initial: string;
  forDocument: boolean;
  onClose: () => void;
  onSaved: (rate: string) => void;
}>) {
  const fm = useFormatMessage();
  const id = useId();
  const [value, setValue] = useState(initial);
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const save = async () => {
    const parsed = parseRate(value);
    const found: Record<string, string> = {};
    if (parsed === null) found.rate = fm(m.rateBad);
    if (!forDocument && !reason.trim()) found.reason = fm(m.reasonNeeded);
    setErrors(found);
    if (parsed === null || Object.keys(found).length) return;
    if (forDocument) {
      onSaved(parsed);
      return;
    }
    setBusy(true);
    const answer = await setOverride(org, {
      currency: from,
      to,
      date,
      rate: parsed,
      reason: reason.trim(),
    });
    setBusy(false);
    if (answer.status === 201) onSaved(parsed);
    else
      setErrors({
        other: (answer.status === 400 && firstError(answer.body as FieldErrors)) || fm(m.failed),
      });
  };
  const error = (field: string) =>
    errors[field] ? (
      <span id={`${id}-${field}-error`} role="alert" className="text-sm text-fg-danger">
        {errors[field]}
      </span>
    ) : null;
  return (
    <Dialog
      open
      onOpenChange={(open) => (open ? null : onClose())}
      title={fm(m.dialogTitle, { from, date })}
      description={forDocument ? fm(m.dialogDocument) : fm(m.dialogDay, { date })}
      closeLabel={fm(m.close)}
      size="sm"
      footer={
        <>
          <Button onClick={onClose}>{fm(m.cancel)}</Button>
          <Button variant="primary" loading={busy} onClick={() => void save()}>
            {fm(m.save)}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${id}-rate`} className="font-medium">
            {fm(m.rate, { from, to })}
          </label>
          <Input
            id={`${id}-rate`}
            inputMode="decimal"
            value={value}
            onChange={(e) => setValue(e.target.value)}
            invalid={Boolean(errors.rate)}
            aria-describedby={errors.rate ? `${id}-rate-error` : undefined}
          />
          {error("rate")}
        </div>
        {forDocument ? null : (
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-reason`} className="font-medium">
              {fm(m.reason)}
            </label>
            <Input
              id={`${id}-reason`}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
              aria-required
              invalid={Boolean(errors.reason)}
              aria-describedby={errors.reason ? `${id}-reason-error` : undefined}
            />
            {error("reason")}
          </div>
        )}
        {error("other")}
      </div>
    </Dialog>
  );
}
