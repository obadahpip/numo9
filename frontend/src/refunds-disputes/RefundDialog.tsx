"use client";

/**
 * The refund dialog (P-05-T08, wireframe p05-631): amount (the maximum shown), reason, note, and
 * the **posting preview before anything happens** — date, Dr Accounts receivable / Cr Stripe
 * Clearing, the invoice's balance after, the locked-period reference. Refusals are the server's
 * sentences (PAD still processing, over what's left, over the approval limit…), shown in place;
 * "Refund $x" is never silently disabled. The dialog keeps one request key while open, so a
 * double click refunds once.
 */
import { Button, Dialog, Input, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  createRefund,
  getRefundDialog,
  REFUND_REASONS,
  type RefundDialogData,
  type RefundReason,
} from "./api";
import { m } from "./messages";

const REASON_LABEL = {
  requested_by_customer: m.reasonRequested,
  duplicate: m.reasonDuplicate,
  fraudulent: m.reasonFraudulent,
  other: m.reasonOther,
} as const;

function newKey(): string {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `k-${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

export interface RefundDialogProps {
  org: string;
  payment: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onDone?: () => void;
}

export function RefundDialog({
  org,
  payment,
  open,
  onOpenChange,
  onDone,
}: Readonly<RefundDialogProps>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<RefundDialogData | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState<RefundReason>("requested_by_customer");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const key = useMemo(() => (open ? newKey() : ""), [open]);

  useEffect(() => {
    if (!open) return;
    let live = true;
    void getRefundDialog(org, payment, amount).then((answer) => {
      if (!live || answer.status !== 200) return;
      setData(answer.body);
      if (!amount) setAmount(answer.body.payment.refundable);
    });
    return () => {
      live = false;
    };
  }, [org, payment, amount, open]);

  const currency = data?.payment.currency ?? "CAD";
  const money = (value: string) => formatMoney(value, { locale, currency });

  async function submit() {
    if (!data) return;
    setBusy(true);
    setError("");
    const answer = await createRefund(org, { payment, amount, reason, note, request_key: key });
    setBusy(false);
    if (answer.status === 201) {
      setMessage(
        t(m.refunded, { amount: money(answer.body.amount), journal: answer.body.journal }),
      );
      onDone?.();
      return;
    }
    setError(answer.body.detail ?? t(m.loadError));
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={data ? t(m.dialogTitle, { invoice: data.payment.invoice }) : t(m.refund)}
      description={
        data
          ? t(m.dialogPaid, {
              method: data.payment.method,
              amount: money(data.payment.amount),
              refunded: money(data.payment.refunded),
            })
          : undefined
      }
      closeLabel={t(m.close)}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="secondary" onClick={() => onOpenChange(false)}>
            {t(m.cancel)}
          </Button>
          {message ? null : (
            <Button variant="primary" disabled={busy || !data} onClick={() => void submit()}>
              {busy ? t(m.refunding) : t(m.refundAmount, { amount: money(amount || "0") })}
            </Button>
          )}
        </div>
      }
    >
      {data ? (
        <div className="flex flex-col gap-3" data-refund-dialog="">
          <label className="flex flex-col gap-1 text-sm">
            {t(m.amount)}
            <Input
              value={amount}
              inputMode="decimal"
              onChange={(event) => setAmount(event.target.value)}
            />
            <span className="text-xs text-fg-muted">
              {t(m.upTo, { amount: money(data.payment.refundable) })}
            </span>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {t(m.reason)}
            <select
              className="rounded-md border border-border px-2 py-1"
              value={reason}
              onChange={(event) => setReason(event.target.value as RefundReason)}
            >
              {REFUND_REASONS.map((value) => (
                <option key={value} value={value}>
                  {t(REASON_LABEL[value])}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            {t(m.note)}
            <Input value={note} onChange={(event) => setNote(event.target.value)} />
          </label>
          <section aria-labelledby="refund-preview" className="rounded-md border border-border p-3">
            <h3 id="refund-preview" className="text-sm font-bold">
              {t(m.previewTitle, { date: data.preview.date })}
            </h3>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-fg-muted">
                    <th scope="col">{t(m.account)}</th>
                    <th scope="col" className="text-right">
                      {t(m.debit)}
                    </th>
                    <th scope="col" className="text-right">
                      {t(m.credit)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.preview.lines.map((line) => (
                    <tr key={line.account} data-preview-line="">
                      <td>
                        {line.contact
                          ? t(m.lineWithContact, { account: line.account, contact: line.contact })
                          : line.account}
                      </td>
                      <td className="text-right tabular-nums">
                        {line.debit === "0.00" ? "" : money(line.debit)}
                      </td>
                      <td className="text-right tabular-nums">
                        {line.credit === "0.00" ? "" : money(line.credit)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-xs text-fg-muted">
              {t(m.balanceAfter, { amount: money(data.preview.invoice_balance_after) })}
            </p>
            {data.preview.reference ? (
              <p className="text-xs text-fg-warning">{data.preview.reference}</p>
            ) : null}
          </section>
          {!data.can_refund && data.refused ? (
            <p
              role="alert"
              className="rounded-md border border-warning bg-warning-subtle p-2 text-sm"
            >
              {data.refused}
            </p>
          ) : null}
          <p role="status" aria-live="polite" className="text-sm">
            {message}
          </p>
          <p role="alert" className="text-sm text-danger">
            {error}
          </p>
        </div>
      ) : (
        <p role="status">{t(m.loading)}</p>
      )}
    </Dialog>
  );
}
