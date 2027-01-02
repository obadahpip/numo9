"use client";

/**
 * Sales ▸ Refunds & disputes (P-05-T08, wireframe p05-630): disputes needing a response first, as
 * cards with the dated countdown (red under 3 days, amber under 7) and Respond; then every dispute
 * and every refund (made in Numo9 or in the Stripe dashboard) with status and the journal posted.
 */
import { Badge, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import {
  countdownTone,
  disputeHref,
  getDisputes,
  getRefunds,
  type Dispute,
  type Refund,
} from "./api";
import { m } from "./messages";

export function Countdown({ dispute }: Readonly<{ dispute: Dispute }>) {
  const t = useFormatMessage();
  if (!dispute.needs_response || !dispute.evidence_due_by || dispute.days_left === null) {
    return <>{t(m.none)}</>;
  }
  return (
    <Badge tone={countdownTone(dispute.days_left)} dot>
      {t(m.daysShort, { date: dispute.evidence_due_by.slice(0, 10), days: dispute.days_left })}
    </Badge>
  );
}

export function RefundsDisputesScreen({ org }: Readonly<{ org: string }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [disputes, setDisputes] = useState<Dispute[] | null>(null);
  const [refunds, setRefunds] = useState<Refund[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let live = true;
    void getDisputes(org).then((answer) => {
      if (!live) return;
      if (answer.status === 200) setDisputes(answer.body.disputes);
      else setFailed(true);
    });
    void getRefunds(org).then((answer) => {
      if (!live) return;
      if (answer.status === 200) setRefunds(answer.body.refunds);
      else setFailed(true);
    });
    return () => {
      live = false;
    };
  }, [org]);

  if (failed) return <p role="alert">{t(m.loadError)}</p>;
  if (!disputes || !refunds) return <p role="status">{t(m.loading)}</p>;
  const money = (value: string, currency: string) => formatMoney(value, { locale, currency });
  const urgent = disputes.filter((d) => d.needs_response);
  return (
    <div className="flex flex-col gap-6" data-refunds-disputes="">
      <h1 className="page-title">{t(m.title)}</h1>
      {urgent.length ? (
        <section aria-labelledby="needs-response" className="flex flex-col gap-3">
          <h2 id="needs-response" className="text-lg font-bold">
            {t(m.needsResponseTitle)}
          </h2>
          {urgent.map((d) => (
            <article
              key={d.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-danger bg-danger-subtle p-4"
              data-urgent-dispute={d.id}
            >
              <div>
                <p className="font-bold">
                  {t(m.disputeCard, {
                    customer: d.customer,
                    invoice: d.invoice.number,
                    amount: money(d.amount, d.currency),
                    reason: d.reason,
                  })}
                </p>
                {d.evidence_due_by && d.days_left !== null ? (
                  <p className="text-sm font-semibold text-danger">
                    {t(m.dueBy, { date: d.evidence_due_by.slice(0, 10), days: d.days_left })}
                  </p>
                ) : null}
              </div>
              <Link
                className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
                href={disputeHref(org, d.id)}
              >
                {t(m.respond)}
              </Link>
            </article>
          ))}
        </section>
      ) : null}
      <section aria-labelledby="all-disputes" className="flex flex-col gap-2">
        <h2 id="all-disputes" className="text-lg font-bold">
          {t(m.disputes)}
        </h2>
        {disputes.length === 0 ? (
          <p className="n9-none">{t(m.noDisputes)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-fg-muted">
                  <th scope="col">{t(m.colDate)}</th>
                  <th scope="col">{t(m.colCustomer)}</th>
                  <th scope="col">{t(m.colInvoice)}</th>
                  <th scope="col" className="text-right">
                    {t(m.colAmount)}
                  </th>
                  <th scope="col">{t(m.colStatus)}</th>
                  <th scope="col">{t(m.colDue)}</th>
                  <th scope="col">{t(m.colPosted)}</th>
                </tr>
              </thead>
              <tbody>
                {disputes.map((d) => (
                  <tr key={d.id} className="border-t border-border" data-dispute={d.id}>
                    <td>{d.created_at.slice(0, 10)}</td>
                    <td>
                      <Link className="underline" href={disputeHref(org, d.id)}>
                        {d.customer}
                      </Link>
                    </td>
                    <td>{d.invoice.number}</td>
                    <td className="text-right tabular-nums">{money(d.amount, d.currency)}</td>
                    <td>{d.status_label}</td>
                    <td>
                      <Countdown dispute={d} />
                    </td>
                    <td>{d.loss_journal || t(m.none)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section aria-labelledby="all-refunds" className="flex flex-col gap-2">
        <h2 id="all-refunds" className="text-lg font-bold">
          {t(m.refunds)}
        </h2>
        {refunds.length === 0 ? (
          <p className="n9-none">{t(m.noRefunds)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-fg-muted">
                  <th scope="col">{t(m.colDate)}</th>
                  <th scope="col">{t(m.colCustomer)}</th>
                  <th scope="col">{t(m.colInvoice)}</th>
                  <th scope="col" className="text-right">
                    {t(m.colAmount)}
                  </th>
                  <th scope="col">{t(m.colStatus)}</th>
                  <th scope="col">{t(m.colMadeIn)}</th>
                  <th scope="col">{t(m.colPosted)}</th>
                </tr>
              </thead>
              <tbody>
                {refunds.map((r) => (
                  <tr key={r.id} className="border-t border-border" data-refund={r.id}>
                    <td>{r.created_at.slice(0, 10)}</td>
                    <td>{r.customer}</td>
                    <td>{r.invoice.number}</td>
                    <td className="text-right tabular-nums">{money(r.amount, r.currency)}</td>
                    <td>{r.status_label}</td>
                    <td>{r.source === "dashboard" ? t(m.madeDashboard) : t(m.madeNumo9)}</td>
                    <td>{r.journal || t(m.none)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
