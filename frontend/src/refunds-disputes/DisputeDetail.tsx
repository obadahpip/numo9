"use client";

/**
 * One dispute (P-05-T08, wireframe p05-632): the deadline countdown, the evidence checklist built
 * from Numo9's records, files the user adds, a note, "Submit evidence to Stripe" (once), what the
 * outcome posts, and the outcome when closed.
 */
import { Badge, Button, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  addDisputeFile,
  countdownTone,
  getDispute,
  refundsDisputesHref,
  submitEvidence,
  type DisputeDetailData,
} from "./api";
import { m } from "./messages";

export function DisputeDetail({ org, dispute }: Readonly<{ org: string; dispute: string }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<DisputeDetailData | null>(null);
  const [status, setStatus] = useState(0);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const answer = await getDispute(org, dispute);
    setStatus(answer.status);
    if (answer.status === 200) setData(answer.body);
  }, [org, dispute]);

  useEffect(() => {
    void load();
  }, [load]);

  async function upload(file: File | undefined) {
    if (!file) return;
    setError("");
    const answer = await addDisputeFile(org, dispute, file);
    if (answer.status !== 201) setError(answer.body.detail ?? t(m.loadError));
    await load();
  }

  async function submit() {
    setBusy(true);
    setError("");
    const answer = await submitEvidence(org, dispute, note);
    setBusy(false);
    if (answer.status !== 200) setError(answer.body.detail ?? t(m.loadError));
    await load();
  }

  if (status === 0) return <p role="status">{t(m.loading)}</p>;
  if (!data) return <p role="alert">{t(m.loadError)}</p>;
  const money = (value: string) => formatMoney(value, { locale, currency: data.currency });
  return (
    <div className="flex flex-col gap-5" data-dispute-detail={data.status}>
      <Link className="text-sm underline" href={refundsDisputesHref(org)}>
        {t(m.back)}
      </Link>
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {t(m.disputeTitle, { invoice: data.invoice.number, amount: money(data.amount) })}
      </h1>
      <p className="text-sm">
        {t(m.disputeReason, { reason: data.reason, status: data.status_label })}
      </p>
      {data.needs_response && data.evidence_due_by && data.days_left !== null ? (
        <p>
          <Badge tone={countdownTone(data.days_left)} dot>
            {t(m.dueBy, { date: data.evidence_due_by.slice(0, 10), days: data.days_left })}
          </Badge>
        </p>
      ) : null}
      <section aria-labelledby="checklist" className="flex max-w-2xl flex-col gap-2">
        <h2 id="checklist" className="text-lg font-bold">
          {t(m.checklist)}
        </h2>
        <ul className="flex flex-col gap-1">
          {data.checklist.map((item) => (
            <li
              key={item.key}
              className="flex items-center justify-between rounded-md border border-border px-3 py-2 text-sm"
              data-evidence={item.key}
            >
              <span>{item.label}</span>
              <Badge tone={item.available ? "success" : "neutral"}>
                {item.available ? t(m.available) : item.detail || t(m.missing)}
              </Badge>
            </li>
          ))}
        </ul>
        {data.can_respond ? (
          <>
            <label className="flex flex-col gap-1 text-sm">
              {t(m.addFile)}
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg"
                onChange={(event) => void upload(event.target.files?.[0])}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              {t(m.evidenceNote)}
              <textarea
                className="min-h-24 rounded-md border border-border p-2"
                value={note}
                onChange={(event) => setNote(event.target.value)}
              />
            </label>
            <Button variant="primary" disabled={busy} onClick={() => void submit()}>
              {t(m.submit)}
            </Button>
          </>
        ) : null}
        {data.evidence_submitted_at ? (
          <p className="text-sm text-fg-muted">
            {t(m.submitted, { date: data.evidence_submitted_at.slice(0, 10) })}
          </p>
        ) : null}
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      </section>
      <section
        aria-labelledby="books"
        className="flex max-w-2xl flex-col gap-1 rounded-lg border border-border p-4 text-sm"
      >
        <h2 id="books" className="font-bold">
          {t(m.booksTitle)}
        </h2>
        <p>{t(m.booksOpen)}</p>
        <p>{t(m.booksLost)}</p>
        <p>{t(m.booksWon)}</p>
        {data.outcome === "lost" ? (
          <p className="font-semibold">
            {t(m.outcomeLost, { fee: money(data.fee), journal: data.loss_journal })}
          </p>
        ) : null}
        {data.outcome === "won" ? <p className="font-semibold">{t(m.outcomeWon)}</p> : null}
      </section>
    </div>
  );
}
