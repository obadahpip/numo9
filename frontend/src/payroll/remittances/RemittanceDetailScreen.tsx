"use client";

/**
 * One remittance (N-07-T13, wireframe N-07.2), `/o/:org/payroll/remittances/:id`: the status chip
 * and due date, the **PD7A-style summary card** (gross payroll, employees in the last pay period,
 * CPP / CPP2 / EI with employee and employer shares, income tax, the amount, paid and the
 * balance), the Québec note, the "recalculated after payment" Check, the runs of the period, the
 * **pay panel** — "Pay from Numo9" disabled with "Pay from Numo9 — available in Tax payments" and
 * **Record payment…** — and the payments with their journals.
 *
 * Record payment opens a dialog (reference, payment date, amount = the balance by default, bank
 * account). One idempotency key per dialog: a double click records once. When the payment takes
 * the bank below zero the ledger asks for a reason: the field appears and the request is sent
 * again with it.
 */
import { Button, Dialog } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatMoney, formatPeriod } from "../runs/format";
import { rmm } from "./messages";
import {
  needsOverrideReason,
  refusalMessage,
  remittanceApi,
  type RemittanceDetail,
} from "./remittanceApi";
import { StatusChip } from "./StatusChip";

/** Separators and the decorative warning mark (the words beside them carry the meaning). */
const SEP = " \u00B7 ";
const SPACE = " ";
const DASH = "\u2014";
const ICON_CHECK = "\u26A0";

const FIELD = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";

function newKey(): string {
  const random =
    typeof crypto !== "undefined" && "randomUUID" in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random()}`;
  return `remit-${random}`;
}

export function RemittanceDetailScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const uid = useId();
  const [item, setItem] = useState<RemittanceDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [open, setOpen] = useState(false);
  const [reference, setReference] = useState("");
  const [paidOn, setPaidOn] = useState("");
  const [amount, setAmount] = useState("");
  const [bank, setBank] = useState("");
  const [reason, setReason] = useState("");
  const [askReason, setAskReason] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const key = useRef("");
  const money = (value: string) => formatMoney(locale, value);

  const load = useCallback(async () => {
    const answer = await remittanceApi.get(org, id);
    if (answer.status === 200) setItem(answer.body);
    else setFailed(true);
  }, [org, id]);

  useEffect(() => {
    void load();
  }, [load]);

  if (failed) {
    return (
      <p role="alert" className="p-6 text-sm text-fg-danger">
        {fm(rmm.unavailable)}
      </p>
    );
  }
  if (!item) {
    return (
      <p role="status" className="p-6 text-sm text-fg-muted">
        {fm(rmm.loading)}
      </p>
    );
  }
  const period = formatPeriod(locale, item.period_start, item.period_end);
  const owing = Number(item.balance) > 0;

  const start = () => {
    key.current = newKey();
    setReference("");
    setPaidOn("");
    setAmount(item.balance);
    setBank(item.bank_accounts[0]?.id ?? "");
    setReason("");
    setAskReason(false);
    setError("");
    setOpen(true);
  };

  const record = async () => {
    if (busy) return;
    if (!reference.trim() || !paidOn || !bank) {
      setError(fm(rmm.required));
      return;
    }
    setBusy(true);
    setError("");
    const answer = await remittanceApi.recordPayment(org, item.id, {
      reference: reference.trim(),
      paid_on: paidOn,
      bank_account: bank,
      amount: amount || null,
      idempotency_key: key.current,
      override_reason: reason,
    });
    setBusy(false);
    if (answer.status === 200 || answer.status === 201) {
      const body = answer.body as RemittanceDetail;
      setItem(body);
      setOpen(false);
      setNotice(
        body.created === false
          ? fm(rmm.alreadyRecorded)
          : fm(rmm.recorded, { number: body.payment?.journal.number ?? "" }),
      );
      return;
    }
    if (needsOverrideReason(answer.body) && !reason) setAskReason(true);
    setError(refusalMessage(answer.body) || fm(rmm.unavailable));
  };

  return (
    <div className="flex flex-col gap-4 p-6">
      <Link href={`/o/${org}/payroll/remittances`} className="text-sm text-fg-link underline">
        {fm(rmm.back)}
      </Link>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(rmm.detailTitle, { period })}
        </h1>
        <StatusChip status={item.status} />
        <p className="text-sm text-fg-muted">
          {fm(rmm.dueLine, {
            date: formatDay(locale, item.due_date),
            account: item.rp_account,
            type: item.remitter_type_label,
          })}
          {item.rolled &&
            SEP + fm(rmm.rolledFrom, { date: formatDay(locale, item.nominal_due_date) })}
          {!item.holidays_checked && SEP + fm(rmm.holidaysNotChecked)}
        </p>
      </div>
      {notice && (
        <p role="status" className="text-sm text-fg-success">
          {notice}
        </p>
      )}
      <div className="grid gap-6 lg:grid-cols-[1fr_24rem]">
        <section
          aria-labelledby={`${uid}-card`}
          data-pd7a-card
          className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
        >
          <h2 id={`${uid}-card`} className="text-lg font-semibold text-fg">
            {fm(rmm.cardTitle)}
          </h2>
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
            <dt className="text-fg">{fm(rmm.grossPayroll)}</dt>
            <dd className="text-end font-semibold text-fg">{money(item.gross_payroll)}</dd>
            <dt className="text-fg">{fm(rmm.employees)}</dt>
            <dd className="text-end font-semibold text-fg">{item.employee_count}</dd>
          </dl>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="p-1 text-start">
                    {fm(rmm.colComponent)}
                  </th>
                  <th scope="col" className="p-1 text-end">
                    {fm(rmm.colEmployee)}
                  </th>
                  <th scope="col" className="p-1 text-end">
                    {fm(rmm.colEmployer)}
                  </th>
                  <th scope="col" className="p-1 text-end">
                    {fm(rmm.colTotal)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {item.components.map((c) => (
                  <tr key={c.key} className="border-t border-border">
                    <th scope="row" className="p-1 text-start font-normal text-fg">
                      {c.label}
                    </th>
                    <td className="p-1 text-end">
                      {c.employee === null ? DASH : money(c.employee)}
                    </td>
                    <td className="p-1 text-end">
                      {c.employer === null ? DASH : money(c.employer)}
                    </td>
                    <td className="p-1 text-end font-semibold">{money(c.total)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm">
            <dt className="font-semibold text-fg">{fm(rmm.amount)}</dt>
            <dd data-amount className="text-end font-semibold text-fg">
              {money(item.amount)}
            </dd>
            <dt className="text-fg">{fm(rmm.paidSoFar)}</dt>
            <dd className="text-end text-fg">{money(item.paid_amount)}</dd>
            <dt className="font-semibold text-fg">{fm(rmm.balance)}</dt>
            <dd className="text-end font-semibold text-fg">{money(item.balance)}</dd>
          </dl>
          <p className="text-xs text-fg-muted">{fm(rmm.amountHelp)}</p>
          {item.rq_note && <p className="text-sm text-fg">{item.rq_note}</p>}
          {item.recalculated_after_payment && owing && (
            <p className="text-sm text-fg-warning">
              <span aria-hidden="true">{ICON_CHECK}</span>
              {SPACE}
              {fm(rmm.recalculatedHelp, { balance: money(item.balance) })}
            </p>
          )}
          <h3 className="text-sm font-semibold text-fg">{fm(rmm.runsTitle)}</h3>
          <ul className="flex flex-col gap-1 text-sm text-fg">
            {item.runs.map((run) => (
              <li key={run.id}>
                {fm(rmm.runLine, {
                  number: run.number,
                  date: formatDay(locale, run.pay_date),
                  amount: money(run.amount),
                })}
                {run.off_cycle && SEP + fm(rmm.offCycle)}
                {run.reversal && SEP + fm(rmm.reversal)}
              </li>
            ))}
          </ul>
        </section>
        <div className="flex flex-col gap-4">
          <section
            aria-labelledby={`${uid}-pay`}
            className="flex flex-col gap-3 rounded-lg border border-border bg-surface p-4"
          >
            <h2 id={`${uid}-pay`} className="text-lg font-semibold text-fg">
              {fm(rmm.payTitle)}
            </h2>
            <div>
              <Button disabled aria-describedby={`${uid}-reason`}>
                {fm(rmm.payButton)}
              </Button>
            </div>
            <p id={`${uid}-reason`} data-pay-state className="text-sm text-fg-muted">
              {item.pay.reason} {item.pay.help}
            </p>
            {owing ? (
              <div className="flex flex-wrap items-center gap-3">
                <Button
                  variant="primary"
                  onClick={start}
                  disabled={!item.can.record_payment}
                  aria-describedby={item.can.record_payment ? undefined : `${uid}-perm`}
                >
                  {fm(rmm.recordButton)}
                </Button>
                {!item.can.record_payment && (
                  <p id={`${uid}-perm`} className="text-sm text-fg-muted">
                    {fm(rmm.noPayPermission)}
                  </p>
                )}
              </div>
            ) : (
              <p className="text-sm text-fg-muted">{fm(rmm.nothingToPay)}</p>
            )}
          </section>
          {item.payments.length > 0 && (
            <section className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4">
              <h2 className="text-lg font-semibold text-fg">{fm(rmm.paymentsTitle)}</h2>
              <ul className="flex flex-col gap-2 text-sm text-fg">
                {item.payments.map((payment) => (
                  <li key={payment.id}>
                    {fm(rmm.paymentLine, {
                      amount: money(payment.amount),
                      date: formatDay(locale, payment.paid_on),
                      bank: payment.bank_account,
                      method: payment.method_label,
                      reference: payment.confirmation,
                    })}
                    {SPACE}
                    <Link href={payment.journal.href} className="text-fg-link underline">
                      {fm(rmm.journalLink, { number: payment.journal.number })}
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      </div>
      <Dialog
        open={open}
        onOpenChange={(next) => !busy && setOpen(next)}
        title={fm(rmm.dialogTitle, { period })}
        description={fm(rmm.dialogIntro)}
        closeLabel={fm(rmm.close)}
        dismissible={!busy}
        footer={
          <>
            <Button onClick={() => setOpen(false)} disabled={busy}>
              {fm(rmm.cancel)}
            </Button>
            <Button variant="primary" disabled={busy} onClick={() => void record()}>
              {busy ? fm(rmm.recording) : fm(rmm.record)}
            </Button>
          </>
        }
      >
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void record();
          }}
          className="flex flex-col gap-3"
        >
          <label className="flex flex-col gap-1 text-sm font-medium text-fg">
            {fm(rmm.referenceLabel)}
            <input
              value={reference}
              required
              autoComplete="off"
              onChange={(event) => setReference(event.target.value)}
              className={FIELD}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium text-fg">
            {fm(rmm.dateLabel)}
            <input
              type="date"
              required
              value={paidOn}
              onChange={(event) => setPaidOn(event.target.value)}
              className={FIELD}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium text-fg">
            {fm(rmm.amountLabel)}
            <input
              inputMode="decimal"
              value={amount}
              onChange={(event) => setAmount(event.target.value)}
              className={FIELD}
            />
          </label>
          <label className="flex flex-col gap-1 text-sm font-medium text-fg">
            {fm(rmm.bankLabel)}
            <select
              value={bank}
              onChange={(event) => setBank(event.target.value)}
              className={FIELD}
            >
              {item.bank_accounts.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.name}
                  {SEP}
                  {option.code}
                </option>
              ))}
            </select>
          </label>
          {askReason && (
            <label className="flex flex-col gap-1 text-sm font-medium text-fg">
              {fm(rmm.reasonLabel)}
              <input
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                className={FIELD}
              />
            </label>
          )}
          <p className="text-xs text-fg-muted">{fm(rmm.onceHint)}</p>
          {error && (
            <p role="alert" className="text-sm font-medium text-fg-danger">
              {error}
            </p>
          )}
        </form>
      </Dialog>
    </div>
  );
}
