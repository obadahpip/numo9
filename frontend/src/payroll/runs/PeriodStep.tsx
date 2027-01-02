"use client";

/**
 * Wizard step 1 of an existing run (N-02-T15, wireframe n02-440): the run's schedule, period
 * (its rank in the year; the 27th / 53rd pay date flagged — income tax still annualised over P)
 * and pay date, then the pre-flight checklist. **Next is disabled while a red item remains**, with
 * the reason beside it ("Fix 2 items before continuing", `aria-describedby`); amber items don't
 * block. A draft or calculated run can be discarded here.
 */
import { useLocale } from "next-intl";
import { useCallback, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { formatDay, formatPeriod } from "./format";
import { pfm } from "./periodMessages";
import { PreflightChecklist } from "./PreflightChecklist";
import { payRunsApi, type PayRunSummary, type Preflight } from "./runApi";

export function PeriodStep({
  org,
  run,
  onNext,
  navigate = (href) => window.location.assign(href),
}: Readonly<{
  org: string;
  run: PayRunSummary;
  onNext: () => void;
  navigate?: (href: string) => void;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale();
  const id = useId();
  const [checks, setChecks] = useState<Preflight | null>(null);
  const onResult = useCallback((result: Preflight | null) => setChecks(result), []);
  const day = (value: string) => formatDay(locale, value);
  const blocking = checks?.blocking ?? 0;
  const reason =
    checks === null
      ? fm(pfm.nextWaiting)
      : blocking > 0
        ? fm(pfm.nextBlocked, { count: blocking })
        : "";
  const period = run.period ?? null;
  const editable = run.status === "draft" || run.status === "calculated";

  const discard = async () => {
    const answer = await payRunsApi.discard(org, run.id);
    if (answer.status === 204 || answer.status === 200) navigate(`/o/${org}/payroll/runs`);
  };

  return (
    <div className="flex flex-col gap-4" data-period-step="">
      <section className="flex flex-col gap-1 rounded-lg border border-border bg-surface p-4 text-sm">
        <p className="font-semibold text-fg">
          {run.schedule && run.run_type === "regular"
            ? fm(pfm.summary, {
                schedule: run.schedule.name,
                period: formatPeriod(locale, run.period_start, run.period_end),
                payDate: day(run.pay_date),
              })
            : fm(pfm.summaryOffCycle, {
                type: fm(pfm.runTypeOption, { type: run.run_type }),
                payDate: day(run.pay_date),
              })}
        </p>
        {period ? (
          <p className="text-fg-muted">
            {fm(pfm.periodNumber, {
              number: period.number,
              total: period.pay_dates_in_year,
              year: run.pay_date.slice(0, 4),
            })}
          </p>
        ) : null}
        {period?.extra ? (
          <p role="note" className="font-medium text-fg-warning" data-extra-period="">
            {fm(pfm.extraPeriod, {
              number: period.number,
              total: period.pay_dates_in_year,
              year: run.pay_date.slice(0, 4),
              periods: period.periods_per_year,
            })}
          </p>
        ) : null}
        {period && period.scheduled_pay_date !== run.pay_date ? (
          <p className="text-fg-muted">
            {fm(pfm.movedPayDate, { date: day(period.scheduled_pay_date) })}
          </p>
        ) : null}
        <p className="text-fg-muted">{fm(pfm.tablesByPayDate, { payDate: day(run.pay_date) })}</p>
      </section>
      <PreflightChecklist org={org} runId={run.id} onResult={onResult} />
      <div className="flex flex-wrap items-center justify-end gap-3">
        {editable && run.can.prepare !== false ? (
          <button
            type="button"
            onClick={() => void discard()}
            className="min-h-11 rounded-md border border-border px-4 text-sm text-fg-danger"
          >
            {fm(pfm.discard)}
          </button>
        ) : null}
        {reason ? (
          <p id={`${id}-reason`} className="text-sm font-medium text-fg-danger" data-next-reason="">
            {reason}
          </p>
        ) : null}
        <button
          type="button"
          onClick={onNext}
          disabled={Boolean(reason)}
          aria-describedby={reason ? `${id}-reason` : undefined}
          className="n9-press min-h-11 rounded-[0.8125rem] bg-surface-accent px-4 text-sm font-semibold text-fg-on-accent hover:bg-surface-accent-hover disabled:opacity-50"
        >
          {fm(pfm.next)}
        </button>
      </div>
    </div>
  );
}
