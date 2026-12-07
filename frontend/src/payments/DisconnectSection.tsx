"use client";

import { Button, Dialog, formatMoney, Input } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useId, useState } from "react";

import type { AppLocale } from "@/i18n/locales";

import { defineMessages, useFormatMessage } from "@/i18n";

import { disconnectStripe, getPending, type Pending } from "./api";

const m = defineMessages({
  title: {
    id: "payments.disconnect.title",
    defaultMessage: "Disconnect Stripe",
    description: "Card heading and button",
  },
  body: {
    id: "payments.disconnect.body",
    defaultMessage:
      "Customers will no longer see a Pay button on your invoices. Refused while payments are still pending.",
    description: "Card text",
  },
  open: { id: "payments.disconnect.open", defaultMessage: "Disconnect…", description: "Button" },
  dialogTitle: {
    id: "payments.disconnect.dialogTitle",
    defaultMessage: "Disconnect Stripe?",
    description: "Dialog title",
  },
  dialogBody: {
    id: "payments.disconnect.dialogBody",
    defaultMessage:
      "Your Stripe account stays yours. Payouts Stripe still owes you are booked when they arrive.",
    description: "Dialog text",
  },
  pending: {
    id: "payments.disconnect.pending",
    defaultMessage:
      "{count, plural, one {# payment is} other {# payments are}} still pending ({amount}). Wait until they settle, then disconnect.",
    description: "Refusal while payments are pending",
  },
  typeIt: {
    id: "payments.disconnect.typeIt",
    defaultMessage: "Type DISCONNECT to confirm",
    description: "Field label",
  },
  confirm: {
    id: "payments.disconnect.confirm",
    defaultMessage: "Disconnect",
    description: "Dialog primary button",
  },
  cancel: { id: "payments.disconnect.cancel", defaultMessage: "Cancel", description: "Button" },
  close: { id: "payments.disconnect.close", defaultMessage: "Close", description: "Close button" },
  part: {
    id: "payments.disconnect.part",
    defaultMessage: "{label}: {count} ({amount})",
    description: "One kind of pending payment: label, how many, amount",
  },
  checking: {
    id: "payments.disconnect.checking",
    defaultMessage: "Checking pending payments…",
    description: "Loading",
  },
});

const WORD = "DISCONNECT";

/** Disconnect flow (P-01-T16, wireframe 602-4/5): typed confirmation, refused while pending. */
export function DisconnectSection({
  org,
  onDisconnected,
}: Readonly<{ org: string; onDisconnected: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale });
  const inputId = useId();
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState<Pending | null>(null);
  const [typed, setTyped] = useState("");
  const [refusal, setRefusal] = useState("");
  const [busy, setBusy] = useState(false);

  const show = async (next: boolean) => {
    setOpen(next);
    setTyped("");
    setRefusal("");
    setPending(null);
    if (!next) return;
    const result = await getPending(org);
    if (result.status === 200) setPending(result.body);
  };

  const confirm = async () => {
    setBusy(true);
    const result = await disconnectStripe(org);
    setBusy(false);
    if (result.status === 200) {
      setOpen(false);
      onDisconnected();
    } else if (result.body.pending) {
      setPending(result.body.pending);
      setRefusal(result.body.detail ?? "");
    } else setRefusal(result.body.detail ?? String(result.status));
  };

  const blocked = (pending?.count ?? 0) > 0;
  return (
    <div className="rounded-lg border border-border p-6" data-payments-disconnect="">
      <h2 className="text-lg font-bold">{fm(m.title)}</h2>
      <p className="mt-1 text-sm text-fg-muted">{fm(m.body)}</p>
      <Dialog
        open={open}
        onOpenChange={(next) => void show(next)}
        title={fm(m.dialogTitle)}
        description={fm(m.dialogBody)}
        closeLabel={fm(m.close)}
        dismissible={!busy}
        trigger={
          <Button variant="secondary" className="mt-4">
            {fm(m.open)}
          </Button>
        }
        footer={
          <>
            <Button variant="secondary" onClick={() => void show(false)}>
              {fm(m.cancel)}
            </Button>
            <Button
              variant="danger"
              loading={busy}
              disabled={blocked || typed.trim() !== WORD || pending === null}
              onClick={() => void confirm()}
            >
              {fm(m.confirm)}
            </Button>
          </>
        }
      >
        {pending === null ? (
          <p className="text-sm text-fg-muted">{fm(m.checking)}</p>
        ) : blocked ? (
          <div
            role="alert"
            className="rounded-md bg-surface-danger-subtle p-3 text-sm text-fg-danger"
            data-disconnect-refusal=""
          >
            <p className="font-semibold">
              {refusal || fm(m.pending, { count: pending.count, amount: money(pending.amount) })}
            </p>
            <ul className="mt-1 list-disc pl-5">
              {pending.parts.map((part) => (
                <li key={part.label}>
                  {fm(m.part, { label: part.label, count: part.count, amount: money(part.amount) })}
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="flex flex-col gap-1">
            <label htmlFor={inputId} className="text-sm font-semibold">
              {fm(m.typeIt)}
            </label>
            <Input
              id={inputId}
              value={typed}
              autoComplete="off"
              onChange={(event) => setTyped(event.target.value)}
            />
            {refusal && (
              <p role="alert" className="text-sm text-fg-danger">
                {refusal}
              </p>
            )}
          </div>
        )}
      </Dialog>
    </div>
  );
}
