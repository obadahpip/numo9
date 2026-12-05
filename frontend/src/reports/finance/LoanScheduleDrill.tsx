"use client";

/**
 * The schedule part of a loan figure's drill drawer (FN-05-T12, wireframe FN-05.1 marker 6): the
 * loan's schedule lines paid in the figure's period (all lines up to the date for a balance), with
 * principal, interest, status and the journal that posted each, and a link to the loan; the
 * standard drill below lists the journal lines of the account behind the figure (its total is
 * the figure).
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { loanUrl } from "@/finance/api";
import { scheduleApi, type ScheduleLine } from "@/finance/schedule/api";
import { useFormatMessage } from "@/i18n";

import { linesInRange } from "./api";
import { fim } from "./messages";

export function LoanScheduleDrill({
  org,
  loan,
  range,
}: {
  org: string;
  loan: string;
  range: { from?: string; to?: string };
}) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [lines, setLines] = useState<ScheduleLine[] | null | "failed">(null);

  useEffect(() => {
    let current = true;
    setLines(null);
    scheduleApi
      .get(org, loan)
      .then((answer) => {
        if (!current) return;
        setLines(answer.status === 200 && answer.body.lines ? answer.body.lines : "failed");
      })
      .catch(() => current && setLines("failed"));
    return () => {
      current = false;
    };
  }, [org, loan]);

  const money = (value: string) => formatMoney(value, { locale });
  const shown = Array.isArray(lines) ? linesInRange(lines, range) : [];
  return (
    <section className="mb-4 flex flex-col gap-2" data-loan-schedule-drill={loan}>
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-fg">{fm(fim.scheduleHeading)}</h3>
        <Link
          className="text-sm text-fg-link underline"
          href={`${loanUrl(org, loan)}?tab=schedule`}
        >
          {fm(fim.openLoan)}
        </Link>
      </div>
      {lines === "failed" ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(fim.scheduleFailed)}
        </p>
      ) : lines === null ? (
        <div aria-busy="true" className="h-12 rounded-md bg-surface-muted" />
      ) : shown.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(fim.scheduleEmpty)}</p>
      ) : (
        <ul className="flex flex-col divide-y divide-border text-sm">
          {shown.map((line) => (
            <li key={line.n} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1.5">
              <span className="font-medium text-fg">
                {fm(fim.scheduleLine, {
                  n: line.n,
                  date: formatDate(line.date, { locale, timeZone: "America/Toronto" }),
                })}
              </span>
              <span>{fm(fim.principal, { amount: money(line.principal) })}</span>
              <span>{fm(fim.interest, { amount: money(line.interest) })}</span>
              <span className="text-fg-muted">{fm(fim.status, { status: line.status })}</span>
              {line.posted_journal ? (
                <Link
                  className="text-fg-link underline"
                  href={`/o/${org}/accounting/journals/${line.posted_journal.id}`}
                >
                  {fm(fim.journal, { number: line.posted_journal.number })}
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
