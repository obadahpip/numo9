"use client";

/**
 * Tax payment detail (G-09-T31, wireframe G-09.3), `/o/:org/tax/payments/:id`:
 *
 * - header: amount and obligation, status chip, confirmation number, payment date, paid-from
 *   account, route, program account, provider reference, attempt; the **receipt** (signed URL of
 *   the Documents file) and the **journal** link once posted; why it failed and the assisted
 *   route's deep link (the next step); a posting problem said in words;
 * - **status timeline** = the payment's `TaxPaymentEvent`s, oldest first, with who (person or
 *   provider / status check / Numo9) and when, the reference or confirmation number they carried;
 * - **actions by status**: approve (awaiting approval, never one's own), cancel (scheduled /
 *   awaiting approval / initiated; submitted when the provider allows — the server answers) with a
 *   confirm dialog and optional reason, retry (failed / cancelled), send again (initiated, not
 *   sent), the bill-payment file and "Confirm the bank processed it" (bank-file route).
 */
import { Button, cn, Dialog, ErrorState, INPUT_BASE, SkeletonText } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { filesApi } from "@/files/api";
import { useFormatMessage } from "@/i18n";

import { firstError, taxPaymentsApi, type PaymentDetail, type TimelineEvent } from "./api";
import { dm } from "./detailMessages";
import { formatDay, formatMoment, formatMoney } from "./format";
import { sm } from "./messages";
import { TaxStatusChip } from "./StatusChip";

export function PaymentDetailScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const ids = useId();
  const [payment, setPayment] = useState<PaymentDetail | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [live, setLive] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");
  const [bankRef, setBankRef] = useState("");

  const load = useCallback(async () => {
    setFailed(false);
    const answer = await taxPaymentsApi.payment(org, id);
    if (answer.status === 200 && answer.body) setPayment(answer.body);
    else setFailed(true);
  }, [org, id]);
  useEffect(() => {
    void load();
  }, [load]);

  if (failed || !payment) {
    return (
      <div className="flex flex-col gap-4">
        {failed ? (
          <ErrorState
            title={fm(dm.loadFailed)}
            retryLabel={fm(dm.retryLoad)}
            onRetry={() => void load()}
          />
        ) : (
          <div role="status" aria-label={fm(dm.loading)}>
            <SkeletonText lines={6} />
          </div>
        )}
      </div>
    );
  }

  async function act(run: () => Promise<{ status: number; body: unknown }>) {
    setBusy(true);
    setError("");
    const answer = await run();
    setBusy(false);
    if (answer.status >= 200 && answer.status < 300) {
      const body = answer.body as Record<string, unknown>;
      const next = (body.payment ?? body) as PaymentDetail;
      const sendError = body.send_error as { message: string } | null | undefined;
      if (sendError) setError(sendError.message);
      if (next.id !== payment?.id) {
        window.location.assign(`/o/${org}/tax/payments/${next.id}`);
        return;
      }
      setPayment(next);
      setLive(fm(dm.done, { status: fm(sm[next.status]).toLowerCase() }));
      return;
    }
    setError(firstError(answer.body) ?? fm(dm.loadFailed));
  }

  async function receipt() {
    if (!payment?.receipt) return;
    const answer = await filesApi.signedUrl(org, payment.receipt.id, "file", true);
    if (answer.status === 200 && answer.body.url) window.location.assign(answer.body.url);
    else setError(fm(dm.loadFailed));
  }

  function eventText(event: TimelineEvent): string {
    return event.from_label
      ? fm(dm.eventMoved, { from: event.from_label, to: event.to_label })
      : fm(dm.eventCreated, { to: event.to_label });
  }

  const facts: [string, string][] = [
    [fm(dm.confirmation), payment.confirmation_no || "—"],
    [fm(dm.paymentDate), payment.payment_date ? formatDay(locale, payment.payment_date) : "—"],
    [fm(dm.paidFrom), payment.source_account?.name ?? "—"],
    [fm(dm.route), payment.route_label],
    [fm(dm.programAccount), payment.obligation.program_account || "—"],
    [fm(dm.providerRef), payment.provider_ref || "—"],
    [fm(dm.attempt), String(payment.attempt_no)],
  ];
  const can = payment.can;

  return (
    <div className="flex flex-col gap-6" data-tax-payment={payment.id}>
      <Link className="text-sm underline" href={`/o/${org}/tax/payments`}>
        {fm(dm.back)}
      </Link>
      <header className="flex flex-wrap items-center gap-3">
        <h1 className="page-title">
          {fm(dm.title, {
            amount: formatMoney(locale, payment.amount),
            label: payment.obligation.label,
          })}
        </h1>
        <TaxStatusChip status={payment.status} />
      </header>
      <dl className="grid max-w-2xl grid-cols-[auto_1fr] gap-x-6 gap-y-1 text-sm">
        {facts.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="text-fg-muted">{label}</dt>
            <dd className="tabular-nums">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="flex flex-wrap items-center gap-3">
        {payment.receipt ? (
          <Button variant="secondary" onClick={() => void receipt()}>
            {fm(dm.receipt)}
          </Button>
        ) : payment.status === "confirmed" ? (
          <p className="text-sm text-fg-muted">{fm(dm.receiptPending)}</p>
        ) : null}
        {payment.journal ? (
          <Link
            className="text-sm font-semibold underline"
            href={`/o/${org}/accounting/journals/${payment.journal.id}`}
          >
            {fm(dm.journal, { number: String(payment.journal.number ?? "") })}
          </Link>
        ) : null}
      </div>
      {payment.posting_error ? (
        <p role="alert" className="text-sm text-fg-warning">
          {fm(dm.postingError, { reason: payment.posting_error })}
        </p>
      ) : null}
      {payment.status === "failed" ? (
        <div className="flex flex-col gap-2 rounded-lg border border-border bg-surface-danger-subtle p-4 text-sm">
          <p className="font-semibold text-fg-danger">
            {fm(dm.failure, { reason: payment.failure_reason })}
          </p>
          <p className="text-fg">{fm(dm.nextStep)}</p>
          {payment.next_step?.link ? (
            <a
              className="font-semibold underline"
              href={payment.next_step.link}
              target="_blank"
              rel="noopener noreferrer"
            >
              {fm(dm.nextStepLink)}
            </a>
          ) : null}
        </div>
      ) : null}
      <section aria-labelledby={`${ids}-timeline`}>
        <h2 id={`${ids}-timeline`} className="mb-2 text-lg font-semibold">
          {fm(dm.timeline)}
        </h2>
        <ol className="flex flex-col gap-3 border-s-2 border-border ps-4" data-timeline="">
          {payment.timeline.map((event, index) => (
            <li key={`${event.at}-${index}`} data-event={event.to} className="flex flex-col">
              <span className="flex items-center gap-2 font-medium">
                <TaxStatusChip status={event.to} />
                <span>{eventText(event)}</span>
              </span>
              <span className="text-xs text-fg-muted">
                {fm(dm.eventBy, {
                  when: formatMoment(locale, event.at),
                  who: event.actor?.name ?? event.source_label,
                })}
              </span>
              {event.data.provider_ref ? (
                <span className="text-xs text-fg-muted">
                  {fm(dm.eventRef, { ref: event.data.provider_ref })}
                </span>
              ) : null}
              {event.data.confirmation_no ? (
                <span className="text-xs text-fg-muted">
                  {fm(dm.eventConfirmation, { number: event.data.confirmation_no })}
                </span>
              ) : null}
              {event.note ? <span className="text-xs text-fg">{event.note}</span> : null}
            </li>
          ))}
        </ol>
      </section>
      {Object.values(can).some(Boolean) ? (
        <section aria-labelledby={`${ids}-actions`} className="flex flex-col gap-3">
          <h2 id={`${ids}-actions`} className="text-lg font-semibold">
            {fm(dm.actions)}
          </h2>
          <div className="flex flex-wrap items-end gap-3">
            {can.approve ? (
              <Button
                disabled={busy}
                onClick={() => void act(() => taxPaymentsApi.approve(org, payment.id))}
              >
                {fm(dm.approve)}
              </Button>
            ) : null}
            {can.send ? (
              <Button
                disabled={busy}
                onClick={() => void act(() => taxPaymentsApi.send(org, payment.id))}
              >
                {fm(dm.send)}
              </Button>
            ) : null}
            {can.retry ? (
              <Button
                disabled={busy}
                onClick={() => void act(() => taxPaymentsApi.retry(org, payment.id))}
              >
                {fm(dm.retry)}
              </Button>
            ) : null}
            {can.download_bank_file ? (
              <a
                className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] border border-border px-4 font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
                href={taxPaymentsApi.bankFileUrl(org, payment.id)}
                onClick={() => setTimeout(() => void load(), 1500)}
              >
                {fm(dm.bankFile)}
              </a>
            ) : null}
            {can.confirm_bank ? (
              <form
                className="flex flex-wrap items-end gap-2"
                onSubmit={(event) => {
                  event.preventDefault();
                  void act(() => taxPaymentsApi.confirmBank(org, payment.id, bankRef));
                }}
              >
                <label className="flex flex-col gap-1 text-sm font-medium" htmlFor={`${ids}-bank`}>
                  {fm(dm.bankReference)}
                  <input
                    id={`${ids}-bank`}
                    required
                    value={bankRef}
                    onChange={(event) => setBankRef(event.target.value)}
                    className={cn(INPUT_BASE, "max-w-xs")}
                  />
                </label>
                <Button type="submit" disabled={busy}>
                  {fm(dm.confirmBank)}
                </Button>
              </form>
            ) : null}
            {can.cancel ? (
              <Button variant="secondary" disabled={busy} onClick={() => setCancelling(true)}>
                {fm(dm.cancel)}
              </Button>
            ) : null}
          </div>
        </section>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" aria-live="polite" className="text-sm text-fg">
        {live}
      </p>
      <Dialog
        open={cancelling}
        onOpenChange={setCancelling}
        title={fm(dm.cancel)}
        description={fm(dm.cancelHelp)}
        closeLabel={fm(dm.keep)}
        footer={
          <>
            <Button variant="ghost" onClick={() => setCancelling(false)}>
              {fm(dm.keep)}
            </Button>
            <Button
              variant="danger"
              disabled={busy}
              onClick={() => {
                setCancelling(false);
                void act(() => taxPaymentsApi.cancel(org, payment.id, reason));
              }}
            >
              {fm(dm.cancelConfirm)}
            </Button>
          </>
        }
      >
        <label className="flex flex-col gap-1 font-medium" htmlFor={`${ids}-reason`}>
          {fm(dm.cancelReason)}
          <input
            id={`${ids}-reason`}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            className={INPUT_BASE}
          />
        </label>
      </Dialog>
    </div>
  );
}
