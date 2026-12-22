"use client";

/**
 * The invoice's reminders (D-07-T11), under a posted invoice: whether reminders go out now (or
 * why not), the badges — paused, disputed, the customer on credit hold —, **Pause / Resume
 * reminders** and **Mark as disputed** (with what is disputed) / **Resolve dispute**; the
 * schedule's steps for this invoice with their days and what happened, and the reminder log —
 * each reminder sent, recorded or skipped, with the reason.
 */
import { Badge, Button, Input, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { refusalText, remindersApi, type InvoiceReminders as State } from "./api";
import { escalationLabel, reasonText, stateLabel, stepWhen } from "./labels";
import { rem } from "./messages";

const POSTED = new Set(["approved", "sent", "partially_paid", "paid"]);

export function InvoiceReminders({
  org,
  invoice,
}: Readonly<{ org: string; invoice: { id: string; status: string } | null }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [state, setState] = useState<State | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [disputing, setDisputing] = useState(false);
  const [reason, setReason] = useState("");
  const shown = Boolean(invoice && POSTED.has(invoice.status));
  const id = invoice?.id ?? "";

  const load = useCallback(() => {
    if (!shown || !id) return;
    setFailed(false);
    void remindersApi
      .invoice(org, id)
      .then((r) =>
        r.status === 200 && Array.isArray(r.body?.log) ? setState(r.body) : setFailed(true),
      )
      .catch(() => setFailed(true));
  }, [org, id, shown]);
  useEffect(load, [load]);

  const act = async (call: () => ReturnType<typeof remindersApi.pause>) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const r = await call();
      if (r.status === 200) {
        setState(r.body);
        setDisputing(false);
        setReason("");
      } else setError(refusalText(r.body, fm(rem.actionFailed)));
    } catch {
      setError(fm(rem.actionFailed));
    } finally {
      setBusy(false);
    }
  };

  if (!shown) return null;
  const money = (amount: string) => formatMoney(amount, { locale });
  const day = (value: string) => formatDate(value, { locale });

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-3"
      data-invoice-reminders=""
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
          {fm(rem.invoiceTitle)}
        </h2>
        {state?.paused ? <Badge tone="warning">{fm(rem.paused)}</Badge> : null}
        {state?.disputed ? <Badge tone="danger">{fm(rem.disputedBadge)}</Badge> : null}
        {state?.credit_hold ? <Badge tone="danger">{fm(rem.holdBadge)}</Badge> : null}
      </div>
      {failed ? (
        <p className="text-sm text-fg-muted" data-reminders-failed="">
          {fm(rem.invoiceFailed)}
        </p>
      ) : !state ? null : (
        <>
          <p className="text-sm text-fg" data-reminder-eligibility="">
            {state.schedule === null
              ? fm(rem.noSchedule)
              : state.eligible
                ? fm(rem.nextUp, { amount: money(state.amount_due) })
                : fm(rem.notReminded, { reason: reasonText(fm, state.reason) })}
          </p>
          {state.schedule === null ? (
            <Link
              href={`/o/${org}/sales/reminders`}
              className="self-start text-sm text-fg-link underline"
            >
              {fm(rem.setUp)}
            </Link>
          ) : null}
          {state.disputed ? (
            <p className="text-sm text-fg" data-dispute="">
              {fm(rem.disputedSince, {
                date: state.disputed_at ? day(state.disputed_at.slice(0, 10)) : "",
                reason: state.dispute_reason,
              })}
            </p>
          ) : null}
          <div className="flex flex-wrap items-end gap-2">
            {state.invoice && invoice?.status !== "paid" ? (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => void act(() => remindersApi.pause(org, id, !state.paused))}
              >
                {state.paused ? fm(rem.resume) : fm(rem.pause)}
              </Button>
            ) : null}
            {state.disputed ? (
              <Button
                size="sm"
                variant="secondary"
                disabled={busy}
                onClick={() => void act(() => remindersApi.dispute(org, id, false))}
              >
                {fm(rem.resolve)}
              </Button>
            ) : disputing ? (
              <>
                <label className="flex flex-col gap-1 text-sm font-medium text-fg">
                  {fm(rem.disputeReason)}
                  <Input value={reason} onChange={(e) => setReason(e.target.value)} />
                </label>
                <Button
                  size="sm"
                  disabled={busy}
                  onClick={() => void act(() => remindersApi.dispute(org, id, true, reason))}
                >
                  {fm(rem.disputeSave)}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setDisputing(false)}>
                  {fm(rem.cancel)}
                </Button>
              </>
            ) : (
              <Button size="sm" variant="secondary" onClick={() => setDisputing(true)}>
                {fm(rem.dispute)}
              </Button>
            )}
          </div>
          {error ? (
            <p role="alert" className="text-sm text-fg-danger">
              {error}
            </p>
          ) : null}
          {state.steps.length ? (
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="w-full text-sm" data-reminder-steps="">
                <caption className="text-left font-semibold text-fg">{fm(rem.stepsTitle)}</caption>
                <thead>
                  <tr className="text-left text-xs text-fg-muted">
                    <th scope="col">{fm(rem.colStep)}</th>
                    <th scope="col">{fm(rem.colDay)}</th>
                    <th scope="col">{fm(rem.colStatus)}</th>
                  </tr>
                </thead>
                <tbody>
                  {state.steps.map((s) => (
                    <tr key={s.id ?? s.offset_days} data-step-state={s.state}>
                      <td>{stepWhen(fm, s.offset_days)}</td>
                      <td>{day(s.day)}</td>
                      <td>
                        {s.state === "skipped" && s.reason
                          ? fm(rem.skippedBecause, { reason: reasonText(fm, s.reason) })
                          : stateLabel(fm, s.state)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-reminder-log="">
              <caption className="text-left font-semibold text-fg">{fm(rem.logTitle)}</caption>
              <thead>
                <tr className="text-left text-xs text-fg-muted">
                  <th scope="col">{fm(rem.colStep)}</th>
                  <th scope="col">{fm(rem.colDay)}</th>
                  <th scope="col">{fm(rem.colStatus)}</th>
                  <th scope="col">{fm(rem.colTo)}</th>
                  <th scope="col" className="text-right">
                    {fm(rem.colAmount)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {state.log.length === 0 ? (
                  <tr>
                    <td colSpan={5} className="text-fg-muted">
                      {fm(rem.logEmpty)}
                    </td>
                  </tr>
                ) : (
                  state.log.map((entry) => (
                    <tr key={entry.id} data-log-status={entry.status}>
                      <td>{stepWhen(fm, entry.offset_days)}</td>
                      <td>{day(entry.scheduled_for)}</td>
                      <td>
                        <span data-log-outcome="">
                          {entry.status === "skipped" && entry.reason
                            ? fm(rem.skippedBecause, { reason: reasonText(fm, entry.reason) })
                            : stateLabel(fm, entry.status)}
                        </span>
                        {entry.escalations.length ? (
                          <span className="block text-xs text-fg-muted">
                            {fm(rem.escalated, {
                              actions: entry.escalations
                                .map((a) => escalationLabel(fm, a))
                                .join(", "),
                            })}
                          </span>
                        ) : null}
                      </td>
                      <td className="break-all">{entry.recipients.join(", ")}</td>
                      <td className="text-right tabular-nums">{money(entry.amount_due)}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
