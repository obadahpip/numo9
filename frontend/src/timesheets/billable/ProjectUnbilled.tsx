"use client";

/**
 * Unbilled work of a project (J-03-T08), on the project page: the approved billable time not yet
 * invoiced (hours and value) and the unbilled billable expenses (at cost, per currency) — the
 * unbilled WIP report's numbers — with **Invoice unbilled**: a new draft invoice for the project's
 * customer with the billable items picker open on the project. An internal project (no customer)
 * says how to invoice it.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { billableApi, hoursText, type ProjectUnbilled as Unbilled } from "./api";
import { bm } from "./messages";

export function ProjectUnbilled({ org, project }: { org: string; project: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [unbilled, setUnbilled] = useState<Unbilled | null>(null);

  useEffect(() => {
    let live = true;
    void billableApi.projectUnbilled(org, project).then((answer) => {
      const body = answer.body;
      if (live && answer.status === 200 && body?.time && body.expenses) setUnbilled(body);
    });
    return () => {
      live = false;
    };
  }, [org, project]);

  if (!unbilled) return null;
  const money = (amount: string, currency?: string) =>
    formatMoney(amount, {
      locale,
      ...(currency && currency !== unbilled.currency ? { currency } : {}),
    });
  const expenses = unbilled.expenses.amounts.length
    ? unbilled.expenses.amounts.map((a) => money(a.amount, a.currency)).join(" · ")
    : money("0");
  const href = unbilled.customer
    ? `/o/${org}/sales/invoices/new?customer=${unbilled.customer.id}&billable=${project}`
    : null;
  const report = `/o/${org}/reports/unbilled-wip?project=${encodeURIComponent(unbilled.project.code)}`;
  return (
    <section
      aria-labelledby="unbilled-title"
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-project-unbilled=""
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="unbilled-title" className="text-lg font-bold">
          {fm(bm.unbilledTitle)}
        </h2>
        <div className="flex flex-wrap items-center gap-3">
          <Link href={report} className="text-sm text-fg-link underline">
            {fm(bm.wipReport)}
          </Link>
          {href ? (
            <Link
              href={href}
              className="n9-press rounded-[0.8125rem] bg-surface-accent px-3 py-2 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
              data-invoice-unbilled=""
            >
              {fm(bm.invoiceUnbilled)}
            </Link>
          ) : (
            <span className="text-sm text-fg-muted">{fm(bm.noCustomer)}</span>
          )}
        </div>
      </div>
      <dl className="grid gap-3 sm:grid-cols-2">
        <div className="flex flex-col">
          <dt className="text-xs font-bold text-fg-muted">{fm(bm.unbilledTime)}</dt>
          <dd className="text-xl font-bold tabular-nums" data-unbilled-time="">
            {fm(bm.unbilledTimeValue, {
              hours: hoursText(unbilled.time.minutes),
              amount: money(unbilled.time.amount),
            })}
          </dd>
        </div>
        <div className="flex flex-col">
          <dt className="text-xs font-bold text-fg-muted">{fm(bm.unbilledExpenses)}</dt>
          <dd className="text-xl font-bold tabular-nums" data-unbilled-expenses="">
            {expenses}
          </dd>
        </div>
      </dl>
    </section>
  );
}
